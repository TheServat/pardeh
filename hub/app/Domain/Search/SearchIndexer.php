<?php

namespace App\Domain\Search;

use App\Domain\Content\BlobStore;
use App\Domain\Content\DefaultRevisionChanged;
use App\Domain\Content\SubtitleParser;
use App\Models\Track;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;

/**
 * Maintains search_docs: one document per track (its DEFAULT revision only, never forks) plus one title document per
 * video. Runs inside the transaction that changed the default, so the index never disagrees with the data.
 */
final class SearchIndexer
{
    public function __construct(private readonly BlobStore $blobs, private readonly SearchIndex $index) {}

    public function handle(DefaultRevisionChanged $event): void
    {
        $track = DB::table('tracks')->where('id', $event->trackId)->first();
        if ($track === null) {
            return;
        }
        $this->indexTrack($track);
        $this->indexVideo((int) $track->video_id);
    }

    /** Refreshes the title document and the denormalised facet columns of every document of a video. */
    public function indexVideo(int $videoId): void
    {
        $video = DB::table('videos')->where('id', $videoId)->first();
        if ($video === null) {
            return;
        }
        $quality = (float) (DB::table('search_docs')->where('video_id', $videoId)->where('kind', Track::SUBTITLE)->max('quality') ?? 0);
        $facets = ['platform' => $video->platform, 'duration_s' => $video->duration_s, 'has_summary' => (bool) $video->has_summary];
        DB::table('search_docs')->where('video_id', $videoId)->update($facets);

        $body = SearchNormalizer::normalize(trim($video->title."\n".($video->channel ?? '')));
        $this->write($videoId, null, 0, '', $body, null, $quality, $facets, $video->created_at);
        foreach (SearchNormalizer::words($video->title.' '.($video->channel ?? '')) as $word) {
            $len = mb_strlen($word);
            if ($len >= 2 && $len <= 40) {
                DB::table('search_terms')->insertOrIgnore(['term' => $word, 'freq' => 0]);
                DB::table('search_terms')->where('term', $word)->increment('freq');
            }
        }
    }

    /** @param  object{id: int, video_id: int, kind: int, language: string, default_revision_id: ?int, cache_blob: mixed}  $track */
    private function indexTrack(object $track): void
    {
        $doc = DB::table('search_docs')->where('track_id', $track->id)->first(['id']);
        if ($track->default_revision_id === null || $track->cache_blob === null) {
            if ($doc !== null) {
                $this->index->remove((int) $doc->id);
                DB::table('search_docs')->where('id', $doc->id)->delete();
            }

            return;
        }
        $text = $this->blobs->get(Bin::r($track->cache_blob));
        $starts = null;
        if ((int) $track->kind === Track::SUBTITLE) {
            $lines = [];
            $startList = [];
            foreach (SubtitleParser::parse($text) as [$start, , $cue]) {
                $lines[] = trim((string) preg_replace('/\s+/u', ' ', SearchNormalizer::normalize($cue)));
                $startList[] = $start;
            }
            $body = implode("\n", $lines);
            $starts = pack('V*', ...$startList);
        } else {
            $body = SearchNormalizer::normalize($text);
        }
        $score = (float) DB::table('revisions')->where('id', $track->default_revision_id)->value('score');
        $video = DB::table('videos')->where('id', $track->video_id)->first(['platform', 'duration_s', 'has_summary', 'created_at']);
        $facets = ['platform' => $video->platform, 'duration_s' => $video->duration_s, 'has_summary' => (bool) $video->has_summary];
        $this->write((int) $track->video_id, (int) $track->id, (int) $track->kind, $track->language, $body, $starts, $score, $facets, $video->created_at);
    }

    /** @param  array<string, mixed>  $facets */
    private function write(int $videoId, ?int $trackId, int $kind, string $language, string $body, ?string $starts, float $quality, array $facets, mixed $createdAt): void
    {
        $row = ['body' => $body, 'starts' => $starts === null ? null : Bin::w($starts), 'quality' => $quality, 'track_id' => $trackId, 'created_at' => $createdAt] + $facets;
        $existing = DB::table('search_docs')->where(['video_id' => $videoId, 'kind' => $kind, 'language' => $language])->value('id');
        if ($existing === null) {
            $id = (int) DB::table('search_docs')->insertGetId($row + ['video_id' => $videoId, 'kind' => $kind, 'language' => $language]);
        } else {
            $id = (int) $existing;
            DB::table('search_docs')->where('id', $id)->update($row);
        }
        $this->index->index($id, $body);
    }

    public function removeVideo(int $videoId): void
    {
        foreach (DB::table('search_docs')->where('video_id', $videoId)->pluck('id') as $id) {
            $this->index->remove((int) $id);
        }
        DB::table('search_docs')->where('video_id', $videoId)->delete();
    }
}
