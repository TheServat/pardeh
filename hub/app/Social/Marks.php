<?php

namespace App\Social;

use App\Models\User;
use Illuminate\Support\Facades\DB;

/**
 * Likes and saves, one row per (user, kind, subject). `set()` states the wanted end state instead of flipping, so a double
 * click, a retry or two tabs all end the same. The counter changes only when the row really appeared or disappeared.
 */
final class Marks
{
    public const KINDS = ['like' => 'likes', 'save' => 'saves'];

    /** @return bool the state after the call */
    public function set(User $user, string $kind, string $type, int $id, bool $on): bool
    {
        if (! isset(self::KINDS[$kind])) {
            throw new SocialException('invalid');
        }
        Guard::user($user);
        if ($on) {
            Guard::subject($type, $id);   // removing a mark of hidden content stays possible
        }
        $key = ['user_id' => $user->id, 'kind' => $kind, 'subject_type' => $type, 'subject_id' => $id];
        DB::transaction(function () use ($key, $on, $kind, $type, $id, $user): void {
            if ($on) {
                if (DB::table('social_marks')->insertOrIgnore($key + ['created_at' => now()]) === 1) {
                    Counters::bump($type, $id, self::KINDS[$kind], 1);
                    $owner = Registry::get($type)->owner($id);
                    if ($kind === 'like' && $owner !== null && $owner !== $user->id) {
                        Notifications::add($owner, 'like', $user->id, $type, $id);
                    }
                    Points::onMark($kind, $type, $id, $user->id, true);
                }
            } elseif (DB::table('social_marks')->where($key)->delete() === 1) {
                Counters::bump($type, $id, self::KINDS[$kind], -1);
                Points::onMark($kind, $type, $id, $user->id, false);
            }
        });

        return $on;
    }

    /** The user's marks on a page of subjects, one query. @param list<int> $ids @return array<string, true> keys "kind:id" */
    public function mine(?User $user, string $type, array $ids): array
    {
        if ($user === null || $ids === []) {
            return [];
        }
        $out = [];
        foreach (DB::table('social_marks')->where(['user_id' => $user->id, 'subject_type' => $type])->whereIn('subject_id', $ids)->get(['kind', 'subject_id']) as $m) {
            $out[$m->kind.':'.$m->subject_id] = true;
        }

        return $out;
    }
}
