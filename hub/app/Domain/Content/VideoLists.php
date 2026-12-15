<?php

namespace App\Domain\Content;

use App\Support\Cursor;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\DB;

/** Browse lists with keyset pagination: latest (only videos with a subtitle) and trending. */
final class VideoLists
{
    /**
     * @return array{items: list<array<string, mixed>>, next_cursor: ?string}
     */
    public function latest(?string $cursor, int $limit = 20, ?string $language = null): array
    {
        $after = Cursor::decode($cursor);
        $q = DB::table('videos')->where('has_subtitle', true)->whereNull('hidden_at')->orderByDesc('id')->limit($limit + 1);
        if ($after !== null && isset($after[0]) && is_int($after[0])) {
            $q->where('id', '<', $after[0]);
        }
        if ($language !== null) {
            $q->whereExists(fn ($s) => $s->from('tracks')->whereColumn('tracks.video_id', 'videos.id')->where('tracks.language', $language)->whereNotNull('tracks.default_revision_id'));
        }

        return $this->page($q->get(), $limit, fn (\stdClass $last) => [(int) $last->id]);
    }

    /**
     * Trending by recent votes and downloads (views count half): sum over the last `$days` daily aggregate rows.
     *
     * @return array{items: list<array<string, mixed>>, next_cursor: ?string}
     */
    public function trending(?string $cursor, int $limit = 20, int $days = 7, ?string $language = null): array
    {
        $score = 'sum(case daily_counters.metric when 3 then 3 * daily_counters.count when 1 then 2 * daily_counters.count else daily_counters.count end)';
        $q = DB::table('daily_counters')->join('videos', 'videos.id', '=', 'daily_counters.video_id')
            ->where('daily_counters.day', '>=', now()->subDays($days)->toDateString())
            ->where('videos.has_subtitle', true)->whereNull('videos.hidden_at')
            ->groupBy('videos.id')->selectRaw("videos.id, $score as score")
            ->orderByRaw("$score desc")->orderByDesc('videos.id')->limit($limit + 1);
        if ($language !== null) {
            $q->whereExists(fn ($s) => $s->from('tracks')->whereColumn('tracks.video_id', 'videos.id')->where('tracks.language', $language)->whereNotNull('tracks.default_revision_id'));
        }
        $after = Cursor::decode($cursor);
        if ($after !== null && count($after) === 2 && is_numeric($after[0]) && is_int($after[1])) {
            $q->havingRaw("($score < ? or ($score = ? and videos.id < ?))", [$after[0], $after[0], $after[1]]);
        }
        $rows = $q->get();
        $videos = DB::table('videos')->whereIn('id', $rows->pluck('id'))->get()->keyBy('id');
        $rows = $rows->map(fn ($r) => (object) ((array) $videos[$r->id] + ['score' => (int) $r->score]));

        return $this->page($rows, $limit, fn (\stdClass $last) => [(int) $last->score, (int) $last->id]);
    }

    /**
     * @param  Collection<int, \stdClass>  $rows
     * @param  callable(\stdClass): list<int>  $key
     * @return array{items: list<array<string, mixed>>, next_cursor: ?string}
     */
    private function page(Collection $rows, int $limit, callable $key): array
    {
        $next = null;
        if ($rows->count() > $limit) {
            $rows = $rows->take($limit);
            $next = Cursor::encode($key($rows->last()));
        }

        return ['items' => $rows->map(fn (\stdClass $v) => [
            'id' => (int) $v->id, 'title' => $v->title, 'channel' => $v->channel, 'duration_s' => $v->duration_s,
            'platform' => (int) $v->platform, 'has_subtitle' => true, 'has_summary' => (bool) $v->has_summary, 'created_at' => (string) $v->created_at,
        ])->values()->all(), 'next_cursor' => $next];
    }
}
