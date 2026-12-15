<?php

namespace App\Domain\Moderation;

use App\Domain\Admin\Moderation;
use App\Domain\Content\BlobStore;
use App\Domain\Content\CueFormat;
use App\Domain\Content\DefaultSelector;
use App\Domain\Content\RevisionReader;
use App\Domain\Roadmaps\RoadmapBuilder;
use App\Domain\Search\SearchIndexer;
use App\Domain\Site\Audit;
use App\Social\Counters;
use App\Domain\Site\Settings;
use App\Models\Revision;
use App\Models\User;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;
use InvalidArgumentException;

/**
 * Hide, restore, dismiss and delete public content for staff (and the automatic adult hide). Each action is one
 * transaction that first locks the item, so two moderators acting on it are serialised; `$expectedHidden` is the optimistic
 * check: the state the moderator saw. The second one gets StateChanged instead of silently repeating or undoing the first.
 */
final class Actions
{
    private const REPORT_COLUMN = ['video' => 'video_id', 'revision' => 'revision_id', 'playlist' => 'playlist_id', 'profile' => 'profile_id', 'comment' => 'comment_id', 'roadmap' => 'roadmap_id'];

    public function __construct(
        private readonly Moderation $moderation,
        private readonly DefaultSelector $selector,
        private readonly BlobStore $blobs,
        private readonly RevisionReader $reader,
    ) {}

    /**
     * @param  ?bool  $expectedHidden  state the actor saw, null when it does not matter
     * @param  string  $flagStatus  confirmed (a person decided) or auto_hidden (the adult threshold)
     */
    public function setHidden(?User $actor, string $type, int $id, bool $hidden, ?bool $expectedHidden = null, ?string $note = null, string $flagStatus = 'confirmed'): void
    {
        DB::transaction(function () use ($actor, $type, $id, $hidden, $expectedHidden, $note, $flagStatus): void {
            $state = $this->lockedState($type, $id);
            if ($expectedHidden !== null && $state !== $expectedHidden) {
                throw new StateChanged('The item changed while you were looking at it.');
            }
            if ($state === $hidden) {
                $this->resolve($actor, $type, $id, $hidden ? $flagStatus : null, $hidden && $flagStatus === 'confirmed' ? 'actioned' : null);

                return;   // already in the wanted state: idempotent
            }
            if ($type === 'comment') {
                DB::table('social_comments')->where('id', $id)->update(['hidden_at' => $hidden ? now() : null]);
                Counters::refreshComments((string) DB::table('social_comments')->where('id', $id)->value('subject_type'), (int) DB::table('social_comments')->where('id', $id)->value('subject_id'));
                Audit::log($actor, $hidden ? 'content.hide' : 'content.restore', 'comment', $id, ['hidden' => ! $hidden], ['hidden' => $hidden], $note);
            } elseif ($type === 'profile') {
                if ($hidden) {
                    DB::table('hidden_profiles')->insertOrIgnore(['user_id' => $id, 'hidden_at' => now(), 'hidden_by' => $actor?->id]);
                } else {
                    DB::table('hidden_profiles')->where('user_id', $id)->delete();
                }
                Audit::log($actor, $hidden ? 'content.hide' : 'content.restore', 'profile', $id, ['hidden' => ! $hidden], ['hidden' => $hidden], $note);
            } elseif ($type === 'roadmap') {
                app(RoadmapBuilder::class)->hide($actor, $id, $hidden, $note);   // the roadmap's own hide path: one source of truth for the flag, audit and leaderboard
            } else {
                $this->moderation->setHidden($actor ?? new User, $type, $id, $hidden);
                if ($note !== null) {
                    Audit::log($actor, 'content.note', $type, $id, null, null, $note);
                }
            }
            $this->resolve($actor, $type, $id, $hidden ? $flagStatus : null, $hidden && $flagStatus === 'confirmed' ? 'actioned' : null);
        });
        Settings::bump();   // public pages, settings and cached search results are keyed on this version
    }

    /** Rejects the open flags and reports of an item (a false alarm). */
    public function dismiss(User $actor, string $type, int $id): void
    {
        DB::transaction(function () use ($actor, $type, $id): void {
            $this->lockedState($type, $id);
            if ($this->resolve($actor, $type, $id, 'dismissed', 'dismissed') === 0) {
                throw new StateChanged('Another moderator already handled this item.');
            }
            Audit::log($actor, 'content.dismiss', $type, $id);
        });
    }

    /** Permanent removal (admin, with a reason). Forks of a deleted revision are rewritten as full snapshots first. */
    public function delete(User $actor, string $type, int $id, string $reason): void
    {
        $reason = trim($reason);
        if ($reason === '' || ! in_array($type, ['video', 'revision', 'playlist', 'comment', 'roadmap'], true)) {
            throw new InvalidArgumentException('A reason is required and profiles cannot be deleted.');
        }
        DB::transaction(function () use ($actor, $type, $id, $reason): void {
            $this->lockedState($type, $id);
            match ($type) {
                'revision' => $this->deleteRevision($id),
                'video' => $this->deleteVideo($id),
                'comment' => $this->deleteComment($id),
            'roadmap' => app(RoadmapBuilder::class)->remove($actor, (object) DB::table('roadmaps')->where('id', $id)->first()),
                default => DB::table('playlists')->where('id', $id)->delete(),
            };
            $this->resolve($actor, $type, $id, 'confirmed', 'actioned');
            Audit::log($actor, 'content.delete', $type, $id, null, null, $reason);
        });
        Settings::bump();
    }

    /** Locks the item and returns whether it is currently hidden. */
    private function lockedState(string $type, int $id): bool
    {
        if (! isset(Subjects::TABLES[$type])) {
            throw new InvalidArgumentException('Unknown content type');
        }
        $table = Subjects::TABLES[$type];
        $row = DB::table($table)->where('id', $id)->lockForUpdate()->first();
        if ($row === null) {
            throw new InvalidArgumentException('Content not found');
        }

        return $type === 'profile' ? DB::table('hidden_profiles')->where('user_id', $id)->exists() : $row->hidden_at !== null;
    }

    /** Closes open flags and reports of the item; returns how many rows were still open. */
    private function resolve(?User $actor, string $type, int $id, ?string $flagStatus, ?string $reportStatus): int
    {
        $n = 0;
        if ($flagStatus !== null) {
            $n += DB::table('moderation_flags')->where(['subject_type' => $type, 'subject_id' => $id, 'status' => 'open'])
                ->update(['status' => $flagStatus, 'handled_by' => $actor?->id, 'handled_at' => now(), 'version' => DB::raw('version + 1'), 'updated_at' => now()]);
        }
        if ($reportStatus !== null) {
            $n += DB::table('reports')->where(self::REPORT_COLUMN[$type], $id)->where('status', 'open')
                ->update(['status' => $reportStatus, 'handled_by' => $actor?->id, 'updated_at' => now()]);
        }

        return $n;
    }

    private function deleteRevision(int $id): void
    {
        $rev = Revision::query()->findOrFail($id);
        DB::table('tracks')->where('id', $rev->track_id)->lockForUpdate()->value('id');   // same lock order as RevisionService::store
        foreach (Revision::query()->where('parent_id', $id)->get() as $child) {
            if (! $child->is_snapshot) {
                // A patch child needs its parent's content: store the child as a full snapshot before the parent goes.
                $sha = $this->blobs->put(CueFormat::toVtt($this->reader->cues($child)));
                $this->blobs->release(Bin::r($child->blob_sha));
                DB::table('revisions')->where('id', $child->id)->update(['blob_sha' => Bin::w($sha), 'is_snapshot' => true, 'depth' => 0]);
            }
            DB::table('revisions')->where('id', $child->id)->update(['parent_id' => $rev->parent_id]);
        }
        $this->blobs->release(Bin::r($rev->blob_sha));
        DB::table('revisions')->where('id', $id)->delete();
        DB::table('tracks')->where('id', $rev->track_id)->where('default_revision_id', $id)->update(['default_revision_id' => null]);
        $this->selector->recompute((int) $rev->track_id);
    }

    private function deleteVideo(int $id): void
    {
        $trackIds = DB::table('tracks')->where('video_id', $id)->pluck('id')->all();
        foreach (DB::table('revisions')->whereIn('track_id', $trackIds)->pluck('blob_sha') as $sha) {
            $this->blobs->release(Bin::r($sha));
        }
        foreach (DB::table('tracks')->whereIn('id', $trackIds)->whereNotNull('cache_blob')->pluck('cache_blob') as $sha) {
            $this->blobs->release(Bin::r($sha));
        }
        app(SearchIndexer::class)->removeVideo($id);
        DB::table('fingerprint_index')->whereIn('fingerprint_id', DB::table('fingerprints')->where('video_id', $id)->select('id'))->delete();
        DB::table('playlist_items')->where('video_id', $id)->update(['video_id' => null]);
        DB::table('daily_counters')->where('video_id', $id)->delete();
        DB::table('video_stats')->where('video_id', $id)->delete();
        DB::table('videos')->where('id', $id)->delete();   // tracks, revisions, votes, identifiers cascade
    }

    /** Removes the comment and its replies, then recounts the subject's comments. */
    private function deleteComment(int $id): void
    {
        $row = DB::table('social_comments')->where('id', $id)->first(['subject_type', 'subject_id']);
        DB::table('social_comments')->where('parent_id', $id)->delete();
        DB::table('social_comments')->where('id', $id)->delete();
        if ($row !== null) {
            Counters::refreshComments($row->subject_type, (int) $row->subject_id);
        }
    }
}
