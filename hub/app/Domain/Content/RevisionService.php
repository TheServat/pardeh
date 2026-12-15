<?php

namespace App\Domain\Content;

use App\Jobs\ScanContent;
use App\Social\Points;
use App\Models\Revision;
use App\Models\Track;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;

/**
 * Creates revisions. One transaction per call; the track row is locked so concurrent uploads and forks of the same
 * track are serialised, and the (track, content_hash) unique key makes retries and duplicates idempotent.
 */
final class RevisionService
{
    public function __construct(
        private readonly BlobStore $blobs,
        private readonly RevisionReader $reader,
        private readonly DefaultSelector $selector,
        private readonly Reputation $reputation,
    ) {}

    /**
     * Stores `$content` as a new revision, a child of `$parentId` when given. Identical content (after
     * normalisation) in the same track returns the existing revision with created=false.
     *
     * @param  array<string, mixed>  $meta  generator metadata: model, provider, mode, cost
     * @return array{revision: Revision, created: bool}
     */
    public function store(Track $track, ?int $userId, string $content, ?int $parentId = null, array $meta = []): array
    {
        $cues = null;
        if ($track->kind === Track::SUBTITLE) {
            $cues = SubtitleParser::parse($content);
            $canonical = CueFormat::toVtt($cues);
        } else {
            $canonical = CueFormat::canonicalText($content);
        }
        $hash = hash('sha256', $canonical, true);

        return DB::transaction(function () use ($track, $userId, $parentId, $meta, $cues, $canonical, $hash): array {
            DB::table('tracks')->where('id', $track->id)->lockForUpdate()->value('id');
            $existing = Revision::query()->where('track_id', $track->id)->where('content_hash', Bin::w($hash))->first();
            if ($existing !== null) {
                return ['revision' => $existing, 'created' => false];
            }
            $parent = null;
            if ($parentId !== null) {
                $parent = Revision::query()->where('track_id', $track->id)->find($parentId);
                if ($parent === null) {
                    throw new InvalidContent('Parent revision does not belong to this track.');
                }
            }

            $payload = $canonical;
            $snapshot = true;
            $depth = 0;
            if ($cues !== null && $parent !== null) {
                $patch = json_encode(CuePatch::diff($this->reader->cues($parent), $cues), JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
                $depth = $parent->depth + 1;
                // A full snapshot every K generations, or when the patch is not much smaller than the full text.
                if ($depth < config('hub.content.snapshot_every') && strlen($patch) <= config('hub.content.snapshot_ratio') * strlen($canonical)) {
                    $payload = $patch;
                    $snapshot = false;
                } else {
                    $depth = 0;
                }
            }

            $sha = $this->blobs->put($payload);
            $id = DB::table('revisions')->insertGetId([
                'track_id' => $track->id, 'parent_id' => $parent?->id, 'user_id' => $userId,
                'is_snapshot' => $snapshot, 'depth' => $depth,
                'blob_sha' => Bin::w($sha), 'content_hash' => Bin::w($hash), 'size' => strlen($canonical),
                'meta' => $meta === [] ? null : json_encode($meta, JSON_UNESCAPED_UNICODE), 'created_at' => now(),
            ]);
            if ($userId !== null) {
                $this->reputation->award($userId, Reputation::UPLOAD, $id, (int) config('hub.reputation.upload'));
            }
            $this->selector->recompute($track->id);
            ScanContent::for('revision', $id);          // public content is checked by the moderation scanner after commit
            Points::forRevision($id);
            ScanContent::for('video', (int) $track->video_id);

            return ['revision' => Revision::query()->findOrFail($id), 'created' => true];
        });
    }

    /** Deletes a dead-end leaf (no children, no votes) and releases its blob. Never used on a default revision. */
    public function pruneLeaf(Revision $revision): bool
    {
        return DB::transaction(function () use ($revision): bool {
            $track = DB::table('tracks')->where('id', $revision->track_id)->lockForUpdate()->first();
            $leaf = $track !== null && $track->default_revision_id !== $revision->id
                && ! DB::table('revisions')->where('parent_id', $revision->id)->exists()
                && ! DB::table('votes')->where('revision_id', $revision->id)->exists()
                && ! DB::table('user_selections')->where('revision_id', $revision->id)->exists();
            if (! $leaf) {
                return false;
            }
            $this->blobs->release(Bin::r($revision->blob_sha));
            DB::table('revisions')->where('id', $revision->id)->delete();

            return true;
        });
    }
}
