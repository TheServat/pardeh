<?php

namespace App\Social;

use Illuminate\Support\Facades\DB;

/**
 * Denormalised counts per subject (likes, saves, comments, followers) so lists never count rows. Likes, saves and followers are
 * changed in the same transaction as the row that causes them, and only when that row really appeared or disappeared (the
 * insert/delete result), so retries and concurrent toggles cannot drift. Comments are recounted from the rows, which is idempotent.
 */
final class Counters
{
    public const COLUMNS = ['likes', 'saves', 'comments', 'followers', 'following'];

    public static function bump(string $type, int $id, string $column, int $delta): void
    {
        DB::table('social_counters')->insertOrIgnore(['subject_type' => $type, 'subject_id' => $id]);
        $c = in_array($column, self::COLUMNS, true) ? $column : throw new \InvalidArgumentException('Unknown counter');
        DB::table('social_counters')->where(['subject_type' => $type, 'subject_id' => $id])
            ->update([$c => DB::raw("case when $c + ($delta) < 0 then 0 else $c + ($delta) end")]);
    }

    /** Recounts the visible comments of a subject (hidden, deleted and banned authors excluded). */
    public static function refreshComments(string $type, int $id): void
    {
        if ($type === '' || $id === 0) {
            return;
        }
        $n = DB::table('social_comments as c')->join('users as u', 'u.id', '=', 'c.user_id')->where(['c.subject_type' => $type, 'c.subject_id' => $id])
            ->whereNull('c.hidden_at')->whereNull('c.deleted_at')->whereNull('u.banned_at')->count();
        DB::table('social_counters')->insertOrIgnore(['subject_type' => $type, 'subject_id' => $id]);
        DB::table('social_counters')->where(['subject_type' => $type, 'subject_id' => $id])->update(['comments' => $n]);
    }

    /** One query for a whole page. @param list<int> $ids @return array<int, array{likes: int, saves: int, comments: int, followers: int, following: int}> */
    public static function many(string $type, array $ids): array
    {
        $out = [];
        foreach ($ids as $id) {
            $out[(int) $id] = ['likes' => 0, 'saves' => 0, 'comments' => 0, 'followers' => 0, 'following' => 0];
        }
        if ($ids !== []) {
            foreach (DB::table('social_counters')->where('subject_type', $type)->whereIn('subject_id', $ids)->get() as $r) {
                $out[(int) $r->subject_id] = ['likes' => (int) $r->likes, 'saves' => (int) $r->saves, 'comments' => (int) $r->comments, 'followers' => (int) $r->followers, 'following' => (int) $r->following];
            }
        }

        return $out;
    }
}
