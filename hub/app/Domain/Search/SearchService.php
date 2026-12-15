<?php

namespace App\Domain\Search;

use App\Domain\Content\BlobStore;
use App\Domain\Content\SubtitleParser;
use App\Models\Track;
use App\Support\Bin;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Search over default revisions. Text matching is delegated to a SearchIndex strategy; ranking is
 *   relevance * (1 + w_pop * ln(1 + popularity)) * quality_factor * recency_factor
 * with all weights in config('hub.search.weights'). Results are grouped per video, each with the best matching
 * "moment" (cue start) and a highlighted snippet.
 */
final class SearchService
{
    public const SORTS = ['relevance', 'latest', 'top'];

    public function __construct(private readonly SearchIndex $index, private readonly BlobStore $blobs) {}

    /**
     * @param  array{language?: ?string, platform?: ?int, min_duration?: ?int, max_duration?: ?int, has_summary?: ?bool, sort?: string}  $filters
     * @return array{results: list<array<string, mixed>>, next_cursor: ?string, did_you_mean: ?string, query: string}
     */
    public function search(string $raw, array $filters = [], ?string $cursor = null, ?int $limit = null): array
    {
        $query = SearchNormalizer::query($raw);
        $limit = max(1, min(50, $limit ?? (int) config('hub.search.page_size')));
        $sort = in_array($filters['sort'] ?? 'relevance', self::SORTS, true) ? ($filters['sort'] ?? 'relevance') : 'relevance';
        $filters['sort'] = $sort;
        if ($query === '') {
            return ['results' => [], 'next_cursor' => null, 'did_you_mean' => null, 'query' => ''];
        }

        $key = 'search:'.\App\Domain\Site\Settings::version().':'.sha1(json_encode([$query, $filters, $this->index->name()], JSON_THROW_ON_ERROR));   // moderation bumps the version, so hidden items leave results at once
        /** @var list<array<string, mixed>> $ranked */
        $ranked = Cache::remember($key, (int) config('hub.search.cache_ttl'), fn () => $this->rank($query, $filters));

        $page = [];
        $after = $cursor !== null ? self::decodeCursor($cursor) : null;
        foreach ($ranked as $row) {
            if ($after !== null && ! self::isAfter($row, $after, $sort)) {
                continue;
            }
            $page[] = $row;
            if (count($page) > $limit) {
                break;
            }
        }
        $next = null;
        if (count($page) > $limit) {
            array_pop($page);
            $last = $page[$limit - 1];
            $next = self::encodeCursor([self::sortKey($last, $sort), $last['video_id']]);
        }
        $results = array_map(fn (array $r) => $this->present($r, $query), $page);

        return ['results' => $results, 'next_cursor' => $next, 'did_you_mean' => count($results) < 3 ? $this->didYouMean($query) : null, 'query' => $query];
    }

    /**
     * @param  array<string, mixed>  $filters
     * @return list<array<string, mixed>>
     */
    private function rank(string $query, array $filters): array
    {
        $base = DB::table('search_docs')->join('videos', 'videos.id', '=', 'search_docs.video_id')->whereNull('videos.hidden_at');
        if (! empty($filters['language'])) {
            $base->whereIn('search_docs.language', [$filters['language'], '']);
        }
        if (isset($filters['platform'])) {
            $base->where('search_docs.platform', $filters['platform']);
        }
        if (isset($filters['min_duration'])) {
            $base->where('search_docs.duration_s', '>=', $filters['min_duration']);
        }
        if (isset($filters['max_duration'])) {
            $base->where('search_docs.duration_s', '<=', $filters['max_duration']);
        }
        if (! empty($filters['has_summary'])) {
            $base->where('search_docs.has_summary', true);
        }
        $matches = $this->index->match($query, $base, (int) config('hub.search.candidates', 300));
        if ($matches === []) {
            return [];
        }
        $docs = DB::table('search_docs')->whereIn('id', array_keys($matches))->get(['id', 'video_id', 'track_id', 'kind', 'language', 'quality', 'created_at']);
        $videoIds = $docs->pluck('video_id')->unique()->all();
        $popularity = $this->popularity($videoIds);
        $w = config('hub.search.weights');
        $perVideo = [];
        foreach ($docs as $d) {
            $rel = $matches[(int) $d->id] * ((int) $d->kind === 0 ? 1.25 : 1.0);    // a title hit is the strongest signal
            $vid = (int) $d->video_id;
            if (! isset($perVideo[$vid]) || $perVideo[$vid]['relevance'] < $rel) {
                $age = max(0.0, (time() - strtotime((string) $d->created_at)) / 86400);
                $perVideo[$vid] = [
                    'video_id' => $vid, 'relevance' => $rel, 'doc_id' => (int) $d->id, 'track_id' => $d->track_id === null ? null : (int) $d->track_id,
                    'kind' => (int) $d->kind, 'language' => $d->language, 'quality' => (float) $d->quality, 'age_days' => $age,
                ];
            }
        }
        $rows = [];
        foreach ($perVideo as $vid => $r) {
            $pop = $popularity[$vid] ?? 0;
            $r['popularity'] = $pop;
            $r['score'] = round(self::finalScore($r['relevance'], $pop, $r['quality'], $r['age_days'], $w), 6);
            $r['created'] = (int) (time() - $r['age_days'] * 86400);
            $rows[] = $r;
        }
        $sort = $filters['sort'] ?? 'relevance';
        usort($rows, fn (array $a, array $b) => [self::sortKey($b, $sort), $b['video_id']] <=> [self::sortKey($a, $sort), $a['video_id']]);

        return $rows;
    }

    /** @param  array<string, float>  $w */
    public static function finalScore(float $relevance, int $popularity, float $quality, float $ageDays, array $w): float
    {
        $pop = 1 + $w['popularity'] * log(1 + $popularity);
        $q = (1 - $w['quality']) + $w['quality'] * $quality;
        $recency = (1 - $w['recency']) + $w['recency'] * (0.5 ** ($ageDays / $w['half_life_days']));

        return $relevance * $pop * $q * $recency;
    }

    /** @param  array<int, int>  $videoIds
     * @return array<int, int> */
    private function popularity(array $videoIds): array
    {
        $out = [];
        foreach (DB::table('video_stats')->whereIn('video_id', $videoIds)->get() as $s) {
            $out[(int) $s->video_id] = (int) $s->downloads + (int) $s->views + 3 * (int) $s->votes;
        }
        $recent = DB::table('daily_counters')->whereIn('video_id', $videoIds)->where('day', '>=', now()->subDays(30)->toDateString())
            ->groupBy('video_id')->selectRaw('video_id, sum(count) as n')->get();
        foreach ($recent as $r) {
            $out[(int) $r->video_id] = ($out[(int) $r->video_id] ?? 0) + (int) $r->n;
        }

        return $out;
    }

    /**
     * @param  array<string, mixed>  $r
     * @return array<string, mixed>
     */
    private function present(array $r, string $query): array
    {
        $video = DB::table('videos')->where('id', $r['video_id'])->first(['id', 'title', 'channel', 'duration_s', 'platform', 'has_summary']);
        $moment = $this->moment($r['video_id'], $query);

        return [
            'video_id' => (int) $video->id, 'title' => $video->title, 'channel' => $video->channel, 'duration_s' => $video->duration_s,
            'platform' => (int) $video->platform, 'has_summary' => (bool) $video->has_summary,
            'score' => $r['score'], 'matched' => $r['kind'] === 0 ? 'title' : (array_search($r['kind'], Track::KINDS, true) ?: 'text'),
            'language' => $r['language'] ?: null, 'moment' => $moment,
        ];
    }

    /**
     * Finds the cue that best matches the query in the video's subtitle documents, mapping the match back to the
     * stored cue start time.
     *
     * @return array{track_id: int, language: string, start_ms: int, text: string, highlight: list<array{0: int, 1: int}>}|null
     */
    private function moment(int $videoId, string $query): ?array
    {
        $words = explode(' ', $query);
        $best = null;
        foreach (DB::table('search_docs')->where('video_id', $videoId)->where('kind', Track::SUBTITLE)->get(['track_id', 'language', 'body', 'starts']) as $doc) {
            $starts = array_values(unpack('V*', Bin::r($doc->starts)) ?: []);
            foreach (explode("\n", $doc->body) as $i => $line) {
                $hits = count(array_filter($words, fn (string $w) => mb_strpos($line, $w) !== false));
                $phrase = mb_strpos($line, $query) !== false ? 1 : 0;
                $score = $hits + $phrase;
                if ($hits > 0 && ($best === null || $score > $best['score']) && isset($starts[$i])) {
                    $best = ['score' => $score, 'track_id' => (int) $doc->track_id, 'language' => $doc->language, 'index' => $i, 'start' => $starts[$i]];
                }
            }
        }
        if ($best === null) {
            return null;
        }
        $text = $this->cueText($best['track_id'], $best['index']) ?? '';

        return ['track_id' => $best['track_id'], 'language' => $best['language'], 'start_ms' => $best['start'], 'text' => $text, 'highlight' => $this->highlights($text, $words)];
    }

    private function cueText(int $trackId, int $index): ?string
    {
        $blob = DB::table('tracks')->where('id', $trackId)->value('cache_blob');
        if ($blob === null) {
            return null;
        }
        $cues = SubtitleParser::parse($this->blobs->get(Bin::r($blob)));

        return isset($cues[$index]) ? str_replace("\n", ' ', $cues[$index][2]) : null;
    }

    /**
     * Character ranges [offset, length] of query words in the original cue text, compared after normalisation.
     *
     * @param  list<string>  $words
     * @return list<array{0: int, 1: int}>
     */
    private function highlights(string $text, array $words): array
    {
        $ranges = [];
        $chars = mb_str_split($text);
        foreach ($words as $w) {
            $len = mb_strlen($w);
            for ($i = 0; $i + $len <= count($chars); $i++) {
                if (SearchNormalizer::normalize(implode('', array_slice($chars, $i, $len))) === $w) {
                    $ranges[] = [$i, $len];
                    $i += $len - 1;
                }
            }
        }
        usort($ranges, fn ($a, $b) => $a[0] <=> $b[0]);

        return $ranges;
    }

    /** Closest known title term for each unknown query word (edit distance <= 2), or null. */
    public function didYouMean(string $query): ?string
    {
        $words = explode(' ', $query);
        $changed = false;
        foreach ($words as $i => $w) {
            if (mb_strlen($w) < 3 || DB::table('search_terms')->where('term', $w)->exists()) {
                continue;
            }
            $best = null;
            $bestD = 3;
            $candidates = DB::table('search_terms')->where('term', 'like', self::like(mb_substr($w, 0, 1)).'%')->orderByDesc('freq')->limit(400)->get();
            foreach ($candidates as $c) {
                $d = self::distance($w, $c->term);
                if ($d < $bestD) {
                    [$best, $bestD] = [$c->term, $d];
                }
            }
            if ($best !== null && $bestD <= (mb_strlen($w) <= 4 ? 1 : 2)) {
                $words[$i] = $best;
                $changed = true;
            }
        }

        return $changed ? implode(' ', $words) : null;
    }

    /** @return list<string> */
    public function suggest(string $prefix, int $limit = 8): array
    {
        $p = SearchNormalizer::query($prefix);
        if (mb_strlen($p) < 2) {
            return [];
        }

        return Cache::remember('suggest:'.sha1($p), 300, fn () => DB::table('search_terms')->where('term', 'like', self::like($p).'%')
            ->orderByDesc('freq')->orderBy('term')->limit($limit)->pluck('term')->all());
    }

    public static function distance(string $a, string $b): int
    {
        $a = mb_str_split($a);
        $b = mb_str_split($b);
        $prev = range(0, count($b));
        foreach ($a as $i => $ca) {
            $cur = [$i + 1];
            foreach ($b as $j => $cb) {
                $cur[] = min($prev[$j + 1] + 1, $cur[$j] + 1, $prev[$j] + ($ca === $cb ? 0 : 1));
            }
            $prev = $cur;
        }

        return $prev[count($b)];
    }

    private static function like(string $s): string
    {
        return addcslashes($s, '%_\\');
    }

    /** @param  array<string, mixed>  $r */
    private static function sortKey(array $r, string $sort): float|int
    {
        return match ($sort) {
            'latest' => $r['created'],
            'top' => $r['popularity'] + $r['quality'],
            default => $r['score'],
        };
    }

    /**
     * @param  array<string, mixed>  $row
     * @param  array{0: float|int, 1: int}  $after
     */
    private static function isAfter(array $row, array $after, string $sort): bool
    {
        return [self::sortKey($row, $sort), $row['video_id']] < [$after[0], $after[1]];
    }

    /** @param  array{0: float|int, 1: int}  $c */
    private static function encodeCursor(array $c): string
    {
        return rtrim(strtr(base64_encode(json_encode($c, JSON_THROW_ON_ERROR)), '+/', '-_'), '=');
    }

    /** @return array{0: float|int, 1: int}|null */
    private static function decodeCursor(string $cursor): ?array
    {
        $d = json_decode((string) base64_decode(strtr($cursor, '-_', '+/')), true);

        return is_array($d) && count($d) === 2 && is_numeric($d[0]) && is_int($d[1]) ? [$d[0], $d[1]] : null;
    }
}
