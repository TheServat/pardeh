<?php

namespace App\Domain\Content;

use Illuminate\Support\Facades\DB;

/** Reputation points with a daily cap against farming. Awards are idempotent per (user, reason, ref). */
final class Reputation
{
    public const UPLOAD = 'upload';

    public const DEFAULT_FORK = 'default';

    public const STAR = 'star';

    /** Returns the points actually granted (0 when already awarded or the daily cap is reached). */
    public function award(int $userId, string $reason, int $refId, int $points, int $ref2 = 0): int
    {
        if ($points <= 0) {
            return 0;
        }

        return DB::transaction(function () use ($userId, $reason, $refId, $points, $ref2): int {
            DB::table('users')->where('id', $userId)->lockForUpdate()->value('id');   // serialises one user's awards
            $day = now()->toDateString();
            $fresh = DB::table('reputation_log')->insertOrIgnore(['user_id' => $userId, 'day' => $day, 'reason' => $reason, 'ref_id' => $refId, 'ref2' => $ref2, 'points' => 0]);
            if ($fresh === 0) {
                return 0;
            }
            $used = (int) DB::table('reputation_log')->where('user_id', $userId)->where('day', $day)->sum('points');
            $grant = max(0, min($points, config('hub.reputation.daily_cap') - $used));
            if ($grant > 0) {
                DB::table('reputation_log')->where(['user_id' => $userId, 'reason' => $reason, 'ref_id' => $refId, 'ref2' => $ref2])->update(['points' => $grant]);
                DB::table('users')->where('id', $userId)->increment('reputation', $grant);
            }

            return $grant;
        });
    }

    /**
     * @return list<array{user_id: int, points: int}>
     */
    public function leaderboard(?int $days = null, int $limit = 50): array
    {
        $q = DB::table('reputation_log')->selectRaw('user_id, sum(points) as pts')->groupBy('user_id')->orderByDesc('pts')->orderBy('user_id')->limit($limit);
        if ($days !== null) {
            $q->where('day', '>=', now()->subDays($days)->toDateString());
        }

        return $q->get()->map(fn ($r) => ['user_id' => (int) $r->user_id, 'points' => (int) $r->pts])->all();
    }
}
