<?php

namespace App\Social;

use App\Models\User;
use Illuminate\Support\Facades\DB;

/** The in-site bell: replies, comments, follows and likes. One row per (user, type, actor, subject), so repeats never pile up. */
final class Notifications
{
    public static function add(int $userId, string $type, int $actorId, string $subjectType, int $subjectId): void
    {
        if ($userId === $actorId) {
            return;
        }
        $key = ['user_id' => $userId, 'type' => $type, 'actor_id' => $actorId, 'subject_type' => $subjectType, 'subject_id' => $subjectId];
        if (DB::table('social_notifications')->insertOrIgnore($key + ['created_at' => now()]) === 0 && $type !== 'like' && $type !== 'follow') {
            DB::table('social_notifications')->where($key)->update(['created_at' => now(), 'read_at' => null]);   // a new reply from the same person shows up again
        }
    }

    public static function unread(User $user): int
    {
        return DB::table('social_notifications')->where('user_id', $user->id)->whereNull('read_at')->count();
    }

    /** @return list<object> */
    public static function recent(User $user, int $limit = 40): array
    {
        return DB::table('social_notifications as n')->join('users as a', 'a.id', '=', 'n.actor_id')->where('n.user_id', $user->id)->whereNull('a.banned_at')
            ->orderByDesc('n.created_at')->orderByDesc('n.id')->limit($limit)->get(['n.*', 'a.username as actor_username', Name::select('a', 'actor_name')])->all();
    }

    public static function markAllRead(User $user): void
    {
        DB::table('social_notifications')->where('user_id', $user->id)->whereNull('read_at')->update(['read_at' => now()]);
    }
}
