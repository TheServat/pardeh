<?php

namespace App\Social;

use App\Models\User;
use Illuminate\Support\Facades\DB;

/** Following contributors. Rules: not yourself, only visible public profiles, only eligible (verified, not banned) users. */
final class Follows
{
    public function set(User $user, int $targetId, bool $on): bool
    {
        Guard::user($user);
        if ($targetId === $user->id) {
            throw new SocialException('self_follow');
        }
        if ($on) {
            Guard::subject('profile', $targetId);
        }
        $key = ['follower_id' => $user->id, 'followee_id' => $targetId];
        DB::transaction(function () use ($key, $on, $targetId, $user): void {
            if ($on) {
                if (DB::table('social_follows')->insertOrIgnore($key + ['created_at' => now()]) === 1) {
                    Counters::bump('profile', $targetId, 'followers', 1);
                    Counters::bump('profile', $user->id, 'following', 1);
                    Notifications::add($targetId, 'follow', $user->id, 'profile', $targetId);
                }
            } elseif (DB::table('social_follows')->where($key)->delete() === 1) {
                Counters::bump('profile', $targetId, 'followers', -1);
                Counters::bump('profile', $user->id, 'following', -1);
            }
        });

        return $on;
    }

    public function isFollowing(?User $user, int $targetId): bool
    {
        return $user !== null && DB::table('social_follows')->where(['follower_id' => $user->id, 'followee_id' => $targetId])->exists();
    }

    /** The viewer's followed ids among `$ids`, one query for a whole page. @param list<int> $ids @return array<int, true> */
    public function among(?User $viewer, array $ids): array
    {
        if ($viewer === null || $ids === []) {
            return [];
        }

        return array_fill_keys(DB::table('social_follows')->where('follower_id', $viewer->id)->whereIn('followee_id', $ids)->pluck('followee_id')->map(fn ($v) => (int) $v)->all(), true);
    }

    /** Ids the user follows, newest first, bounded (used for ranking only; the "following" feed uses a subquery). @return list<int> */
    public function followingIds(User $user, int $limit = 2000): array
    {
        return DB::table('social_follows')->where('follower_id', $user->id)->orderByDesc('created_at')->limit($limit)->pluck('followee_id')->map(fn ($v) => (int) $v)->all();
    }

    /**
     * One page of a member's followers or followees, newest first, by keyset (created_at, id) so deep pages cost the same as the first
     * and a follow or unfollow between two page loads never repeats or skips a row. Banned and hidden members are filtered in SQL.
     *
     * @param  'followers'|'following'  $direction
     * @return array{items: list<array<string, mixed>>, next: ?string}
     */
    public function page(int $userId, string $direction, ?string $cursor, ?User $viewer, int $limit = 30): array
    {
        $limit = max(1, min(100, $limit));
        [$self, $other] = $direction === 'followers' ? ['followee_id', 'follower_id'] : ['follower_id', 'followee_id'];
        $q = Visibility::users()->join('social_follows as f', 'f.'.$other, '=', 'u.id')->where('f.'.$self, $userId);
        if ($cursor !== null && ($c = self::decode($cursor)) !== null) {
            $q->where(fn ($w) => $w->where('f.created_at', '<', $c[0])->orWhere(fn ($x) => $x->where('f.created_at', $c[0])->where('f.'.$other, '<', $c[1])));
        }
        $rows = $q->orderByDesc('f.created_at')->orderByDesc('f.'.$other)->limit($limit + 1)->get(['u.id', 'u.username', 'u.avatar_version', Name::select(), 'f.created_at as followed_at']);
        $more = $rows->count() > $limit;
        $rows = $rows->take($limit);
        $mine = $this->among($viewer, $rows->pluck('id')->map(fn ($v) => (int) $v)->all());
        $last = $rows->last();

        return ['items' => $rows->map(fn ($r) => ['id' => (int) $r->id, 'username' => $r->username, 'name' => (string) $r->name, 'avatar' => Avatar::url((int) $r->id, (int) $r->avatar_version), 'avatar_version' => (int) $r->avatar_version, 'is_following' => isset($mine[(int) $r->id])])->all(),
            'next' => $more && $last !== null ? self::encode((string) $last->followed_at, (int) $last->id) : null];
    }

    private static function encode(string $at, int $id): string
    {
        return rtrim(strtr(base64_encode($at.'|'.$id), '+/', '-_'), '=');
    }

    /** @return ?array{0: string, 1: int} null for anything that is not a cursor we issued */
    private static function decode(string $cursor): ?array
    {
        $raw = base64_decode(strtr($cursor, '-_', '+/'), true);

        return $raw !== false && preg_match('/^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\|(\d+)$/', $raw, $m) === 1 ? [$m[1], (int) $m[2]] : null;
    }
}
