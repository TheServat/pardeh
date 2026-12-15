<?php

namespace App\Domain\Content;

use App\Models\Revision;
use App\Models\Track;
use App\Support\Bin;
use RuntimeException;

/** Rebuilds the full canonical content of a revision from its snapshot and patch chain (at most K steps). */
final class RevisionReader
{
    public function __construct(private readonly BlobStore $blobs) {}

    public function fullText(Revision $revision): string
    {
        $track = Track::query()->find($revision->track_id);
        if ($track !== null && $track->default_revision_id === $revision->id && $track->cache_blob !== null) {
            return $this->blobs->get(Bin::r($track->cache_blob));
        }
        if ($track?->kind !== Track::SUBTITLE) {
            return $this->blobs->get(Bin::r($revision->blob_sha));
        }

        return CueFormat::toVtt($this->cues($revision));
    }

    /** @return list<array{0: int, 1: int, 2: string}> */
    public function cues(Revision $revision): array
    {
        $chain = [];
        $node = $revision;
        while (! $node->is_snapshot) {
            $chain[] = $node;
            $node = $node->parent_id !== null ? Revision::query()->find($node->parent_id) : null;
            if ($node === null || count($chain) > 64) {
                throw new RuntimeException('Broken revision chain.');
            }
        }
        $cues = SubtitleParser::parse($this->blobs->get(Bin::r($node->blob_sha)));
        foreach (array_reverse($chain) as $patchRevision) {
            $patch = json_decode($this->blobs->get(Bin::r($patchRevision->blob_sha)), true, 512, JSON_THROW_ON_ERROR);
            $cues = CuePatch::apply($cues, $patch);
        }

        return $cues;
    }
}
