<?php

namespace App\Domain\Content;

use App\Models\Revision;
use App\Models\Track;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;

/** Chooses a track's default revision: highest Wilson score with enough votes, else the original. */
final class DefaultSelector
{
    public function __construct(
        private readonly BlobStore $blobs,
        private readonly RevisionReader $reader,
        private readonly Reputation $reputation,
    ) {}

    public function recompute(int $trackId): void
    {
        DB::transaction(function () use ($trackId): void {
            $track = DB::table('tracks')->where('id', $trackId)->lockForUpdate()->first();
            if ($track === null) {
                return;
            }
            $revs = DB::table('revisions')->where('track_id', $trackId)->whereNull('hidden_at')->orderBy('id')->get(['id', 'user_id', 'stars_count', 'score']);
            $chosen = null;
            $minVotes = (int) config('hub.content.min_votes');
            foreach ($revs as $r) {
                if ($r->stars_count >= $minVotes && ($chosen === null || $r->score > $chosen->score)) {
                    $chosen = $r;
                }
            }
            $chosen ??= $revs->first();
            $chosenId = $chosen?->id;

            if ($chosenId === $track->default_revision_id && ($chosenId === null || $track->cache_blob !== null)) {
                return;
            }
            $newCache = null;
            if ($chosenId !== null) {
                // Cache the reconstructed default as a blob so serving it never walks a patch chain.
                $newCache = $this->blobs->put($this->reader->fullText(Revision::query()->findOrFail($chosenId)));
            }
            if ($track->cache_blob !== null) {
                $this->blobs->release(Bin::r($track->cache_blob));
            }
            DB::table('tracks')->where('id', $trackId)->update([
                'default_revision_id' => $chosenId,
                'cache_blob' => $newCache === null ? null : Bin::w($newCache),
                'updated_at' => now(),
            ]);
            if ($chosen !== null && $chosen->user_id !== null && $chosenId !== $revs->first()->id) {
                $this->reputation->award((int) $chosen->user_id, Reputation::DEFAULT_FORK, (int) $chosenId, (int) config('hub.reputation.default_fork'));
            }
            $this->refreshVideoFlags((int) $track->video_id);
            event(new DefaultRevisionChanged($trackId));
        });
    }

    /** The revision a given user should see: their remembered pick if still valid, else the default. */
    public function forUser(?int $userId, Track $track): ?int
    {
        if ($userId !== null) {
            $picked = DB::table('user_selections')->join('revisions', 'revisions.id', '=', 'user_selections.revision_id')
                ->where('user_selections.user_id', $userId)->where('user_selections.track_id', $track->id)->whereNull('revisions.hidden_at')
                ->value('revisions.id');
            if ($picked !== null) {
                return (int) $picked;
            }
        }

        return $track->default_revision_id;
    }

    public function choose(int $userId, Track $track, int $revisionId): void
    {
        $valid = DB::table('revisions')->where('id', $revisionId)->where('track_id', $track->id)->whereNull('hidden_at')->exists();
        if (! $valid) {
            throw new InvalidContent('Revision does not belong to this track.');
        }
        DB::table('user_selections')->upsert([['user_id' => $userId, 'track_id' => $track->id, 'revision_id' => $revisionId]], ['user_id', 'track_id'], ['revision_id']);
    }

    private function refreshVideoFlags(int $videoId): void
    {
        $has = fn (int $kind): bool => DB::table('tracks')->where('video_id', $videoId)->where('kind', $kind)->whereNotNull('default_revision_id')->exists();
        DB::table('videos')->where('id', $videoId)->update(['has_subtitle' => $has(Track::SUBTITLE), 'has_summary' => $has(Track::SUMMARY), 'updated_at' => now()]);
    }
}
