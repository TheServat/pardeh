<?php

namespace App\Domain\Content;

use Illuminate\Support\Facades\DB;

/** Daily aggregate counters: one upserted row per (video, day, metric); rolled up periodically. */
final class Counters
{
    public const DOWNLOAD = 1;

    public const VIEW = 2;

    public const VOTE = 3;

    public function hit(int $videoId, int $metric, int $by = 1): void
    {
        DB::table('daily_counters')->upsert(
            [['video_id' => $videoId, 'day' => now()->toDateString(), 'metric' => $metric, 'count' => $by]],
            ['video_id', 'day', 'metric'],
            ['count' => DB::raw('daily_counters.count + '.(int) $by)],
        );
    }

    /** Folds day rows older than `$keepDays` into video_stats and deletes them. Returns the folded row count. */
    public function rollup(int $keepDays = 30): int
    {
        return DB::transaction(function () use ($keepDays) {
            $cut = now()->subDays($keepDays)->toDateString();
            $rows = DB::table('daily_counters')->where('day', '<', $cut)->groupBy('video_id', 'metric')
                ->selectRaw('video_id, metric, sum(count) as n')->get();
            foreach ($rows as $r) {
                $col = [self::DOWNLOAD => 'downloads', self::VIEW => 'views', self::VOTE => 'votes'][$r->metric] ?? null;
                if ($col === null) {
                    continue;
                }
                DB::table('video_stats')->insertOrIgnore(['video_id' => $r->video_id]);
                DB::table('video_stats')->where('video_id', $r->video_id)->update([$col => DB::raw($col.' + '.(int) $r->n)]);
            }

            return DB::table('daily_counters')->where('day', '<', $cut)->delete();
        });
    }
}
