<?php

namespace App\Social;

use App\Models\User;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Who produced the most, per Tehran day, week, Solar Hijri month and all time. The ledger (`social_points`) is aggregated into
 * `social_leaderboard` (idempotent: a period is deleted and written again in one transaction); pages and the API only read that
 * table. Banned users, hidden profiles, hidden or deleted revisions and invisible roadmaps never count, and the caps in
 * config/social.php stop one video or one day from being farmed.
 */
final class Leaderboard
{
    /** Writes the stored rows of every period. With `$previous` also the periods just closed (for the trend arrows). */
    public function aggregateAll(bool $previous = true): void
    {
        $lock = Cache::lock('social:aggregate', 300);
        if (! $lock->get()) {
            return;
        }
        try {
            foreach (Period::ALL as $period) {
                [$start, $end] = Period::bounds($period);
                $this->aggregate($period, $start, $end);
                if ($previous && ($prev = Period::previous($period)) !== null) {
                    $this->aggregate($period, $prev[0], $prev[1]);
                }
            }
        } finally {
            $lock->release();
        }
    }

    public function aggregate(string $period, string $start, string $end): void
    {
        $caps = config('social.caps');
        $roadmaps = app(RoadmapSource::class)->visibleIds();
        $q = DB::table('social_points as p')->join('users as u', 'u.id', '=', 'p.user_id')->whereNull('u.banned_at')
            ->whereNotExists(fn ($s) => $s->from('hidden_profiles')->whereColumn('hidden_profiles.user_id', 'u.id'))
            ->whereBetween('p.day', [$start, $end])
            ->where(fn ($w) => $w->where('p.revision_id', 0)->orWhereExists(fn ($s) => $s->from('revisions as r')->join('tracks as t', 't.id', '=', 'r.track_id')->join('videos as v', 'v.id', '=', 't.video_id')
                ->whereColumn('r.id', 'p.revision_id')->whereNull('r.hidden_at')->whereNull('v.hidden_at')))
            ->where(fn ($w) => $w->where('p.grp', '!=', 'roadmap')->when($roadmaps !== [], fn ($x) => $x->orWhereIn('p.ref_id', $roadmaps)))
            ->selectRaw("p.user_id, p.grp, p.day, case when p.grp = 'subtitle' then p.video_id else 0 end as ck, sum(p.pts) as s")
            ->groupByRaw("p.user_id, p.grp, p.day, case when p.grp = 'subtitle' then p.video_id else 0 end");
        $totals = [];
        foreach ($q->get() as $row) {
            $cap = match ($row->grp) {
                'subtitle' => (int) $caps['subtitle_per_video_day'], 'stars' => (int) $caps['stars_per_day'], default => (int) $caps['roadmap_per_day'],
            };
            $totals[(int) $row->user_id][$row->grp] = ($totals[(int) $row->user_id][$row->grp] ?? 0) + min((int) $row->s, $cap);
        }
        $rows = [];
        foreach ($totals as $uid => $g) {
            $rows[] = ['user_id' => $uid, 'subtitle_pts' => $g['subtitle'] ?? 0, 'roadmap_pts' => $g['roadmap'] ?? 0, 'stars_pts' => $g['stars'] ?? 0, 'points' => array_sum($g)];
        }
        usort($rows, fn (array $a, array $b) => [$b['points'], $a['user_id']] <=> [$a['points'], $b['user_id']]);
        $rank = 0;
        $last = null;
        foreach ($rows as $i => &$r) {
            $rank = $r['points'] === $last ? $rank : $i + 1;   // ties share a rank
            $last = $r['points'];
            $r += ['period' => $period, 'period_start' => $start, 'rank' => $rank];
        }
        unset($r);
        DB::transaction(function () use ($period, $start, $rows): void {
            DB::table('social_leaderboard')->where(['period' => $period, 'period_start' => $start])->delete();
            foreach (array_chunk($rows, 400) as $chunk) {
                DB::table('social_leaderboard')->insert($chunk);
            }
        });
    }

    /**
     * @return array{period: string, start: string, end: string, items: list<array<string, mixed>>, me: ?array<string, mixed>, empty: bool, early: bool}
     */
    public function page(string $period, ?User $me = null, int $limit = 50): array
    {
        $period = in_array($period, Period::ALL, true) ? $period : 'week';
        [$start, $end] = Period::bounds($period);
        $prev = Period::previous($period);
        $rows = DB::table('social_leaderboard as l')->join('users as u', 'u.id', '=', 'l.user_id')->where(['l.period' => $period, 'l.period_start' => $start])
            ->whereNull('u.banned_at')->whereNotExists(fn ($s) => $s->from('hidden_profiles')->whereColumn('hidden_profiles.user_id', 'u.id'))
            ->orderBy('l.rank')->orderBy('l.user_id')->limit($limit)->get(['l.*', 'u.username', 'u.avatar_version', Name::select()]);
        $before = $prev === null ? collect() : DB::table('social_leaderboard')->where(['period' => $period, 'period_start' => $prev[0]])->whereIn('user_id', $rows->pluck('user_id'))->pluck('rank', 'user_id');
        $hasPrev = $prev !== null && DB::table('social_leaderboard')->where(['period' => $period, 'period_start' => $prev[0]])->exists();
        $items = $rows->map(fn ($r) => $this->present($r, $before, $hasPrev))->all();
        $mine = null;
        if ($me !== null) {
            $own = DB::table('social_leaderboard')->where(['period' => $period, 'period_start' => $start, 'user_id' => $me->id])->first();
            $ranks = $prev === null ? collect() : DB::table('social_leaderboard')->where(['period' => $period, 'user_id' => $me->id, 'period_start' => $prev[0]])->pluck('rank', 'user_id');   // no previous period: no query (a '' date is invalid on PostgreSQL)
            $mine = $own === null ? null : $this->present((object) ((array) $own + ['name' => Name::of($me), 'username' => $me->username, 'avatar_version' => $me->avatar_version]), $ranks, $hasPrev);
        }

        return ['period' => $period, 'start' => $start, 'end' => $end, 'items' => $items, 'me' => $mine, 'empty' => $items === [], 'early' => count($items) < 3];
    }

    /** @param \Illuminate\Support\Collection<int|string, mixed> $before */
    private function present(object $r, $before, bool $hasPrev): array
    {
        $old = $before[$r->user_id] ?? null;

        return ['rank' => (int) $r->rank, 'user_id' => (int) $r->user_id, 'name' => (string) $r->name, 'username' => $r->username ?? null, 'avatar_version' => (int) ($r->avatar_version ?? 0), 'avatar' => Avatar::url((int) $r->user_id, (int) ($r->avatar_version ?? 0)), 'points' => (int) $r->points,
            'breakdown' => ['subtitles' => (int) $r->subtitle_pts, 'roadmaps' => (int) $r->roadmap_pts, 'stars' => (int) $r->stars_pts],
            'trend' => ! $hasPrev ? null : ($old === null ? 'new' : ((int) $r->rank < (int) $old ? 'up' : ((int) $r->rank > (int) $old ? 'down' : 'same')))];
    }

    /** Per-user totals for a profile page (all time, from the stored aggregate). @return array{points: int, rank: ?int, breakdown: array<string, int>} */
    public function forUser(int $userId): array
    {
        $r = DB::table('social_leaderboard')->where(['period' => 'all', 'period_start' => Period::ALL_START, 'user_id' => $userId])->first();

        return ['points' => (int) ($r->points ?? 0), 'rank' => $r === null ? null : (int) $r->rank,
            'breakdown' => ['subtitles' => (int) ($r->subtitle_pts ?? 0), 'roadmaps' => (int) ($r->roadmap_pts ?? 0), 'stars' => (int) ($r->stars_pts ?? 0)]];
    }
}
