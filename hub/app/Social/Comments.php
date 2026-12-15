<?php

namespace App\Social;

use App\Jobs\ScanContent;
use App\Models\User;
use Illuminate\Support\Facades\DB;

/**
 * Comments with one level of replies. Every comment is public text: it is queued for the moderation scanner (term lists, the
 * optional AI layer, automatic adult hide) right after it is stored, it can be reported, and moderators can hide or delete it.
 */
final class Comments
{
    public const MAX_LENGTH = 1000;

    public const PAGE = 20;

    public function add(User $user, string $type, int $id, string $body, ?int $parentId = null): int
    {
        Guard::user($user);
        Guard::subject($type, $id);
        $body = self::clean($body);

        return DB::transaction(function () use ($user, $type, $id, $body, $parentId): int {
            $parent = null;
            if ($parentId !== null) {
                $parent = DB::table('social_comments')->where('id', $parentId)->lockForUpdate()->first();
                if ($parent === null || $parent->parent_id !== null || $parent->subject_type !== $type || (int) $parent->subject_id !== $id || $parent->hidden_at !== null || $parent->deleted_at !== null) {
                    throw new SocialException('bad_parent');   // replies are one level deep
                }
            }
            // A double submit or a retry within a minute returns the first comment instead of posting twice.
            $dup = DB::table('social_comments')->where(['user_id' => $user->id, 'subject_type' => $type, 'subject_id' => $id, 'body' => $body])->where('parent_id', $parentId)->where('created_at', '>', now()->subMinute())->value('id');
            if ($dup !== null) {
                return (int) $dup;
            }
            $cid = (int) DB::table('social_comments')->insertGetId(['subject_type' => $type, 'subject_id' => $id, 'user_id' => $user->id, 'parent_id' => $parentId, 'body' => $body, 'created_at' => now()]);
            Counters::refreshComments($type, $id);
            $owner = Registry::get($type)->owner($id);
            if ($parent !== null && (int) $parent->user_id !== $user->id) {
                Notifications::add((int) $parent->user_id, 'reply', $user->id, $type, $id);
            }
            if ($owner !== null && $owner !== $user->id && (int) ($parent->user_id ?? 0) !== $owner) {
                Notifications::add($owner, 'comment', $user->id, $type, $id);
            }
            ScanContent::for('comment', $cid);

            return $cid;
        });
    }

    public function edit(User $user, int $commentId, string $body): void
    {
        Guard::user($user);
        $body = self::clean($body);
        DB::transaction(function () use ($user, $commentId, $body): void {
            $c = DB::table('social_comments')->where('id', $commentId)->lockForUpdate()->first();
            if ($c === null || (int) $c->user_id !== $user->id || $c->deleted_at !== null || $c->hidden_at !== null) {
                throw new SocialException('not_found');
            }
            if ($c->body !== $body) {
                DB::table('social_comments')->where('id', $commentId)->update(['body' => $body, 'edited_at' => now()]);
                ScanContent::for('comment', $commentId);
            }
        });
    }

    /** The author removes their own comment (soft: a thread with replies keeps its place as "deleted"). */
    public function delete(User $user, int $commentId): void
    {
        DB::transaction(function () use ($user, $commentId): void {
            $c = DB::table('social_comments')->where('id', $commentId)->lockForUpdate()->first();
            if ($c === null || (int) $c->user_id !== $user->id) {
                throw new SocialException('not_found');
            }
            if ($c->deleted_at === null) {
                DB::table('social_comments')->where('id', $commentId)->update(['deleted_at' => now(), 'body' => '']);
                Counters::refreshComments($c->subject_type, (int) $c->subject_id);
            }
        });
    }

    /**
     * One page of top-level comments with all their replies, in two queries. Hidden comments and banned authors never appear.
     *
     * @return array{items: list<array<string, mixed>>, has_more: bool}
     */
    public function page(string $type, int $id, int $page = 1): array
    {
        $base = fn () => DB::table('social_comments as c')->join('users as u', 'u.id', '=', 'c.user_id')->where(['c.subject_type' => $type, 'c.subject_id' => $id])
            ->whereNull('c.hidden_at')->whereNull('u.banned_at')->whereNotExists(fn ($s) => $s->from('hidden_profiles')->whereColumn('hidden_profiles.user_id', 'u.id'))
            ->select('c.id', 'c.user_id', 'c.parent_id', 'c.body', 'c.created_at', 'c.edited_at', 'c.deleted_at', 'u.username', 'u.avatar_version', Name::select());
        $top = $base()->whereNull('c.parent_id')->where(fn ($q) => $q->whereNull('c.deleted_at')->orWhereExists(fn ($s) => $s->from('social_comments as r')->whereColumn('r.parent_id', 'c.id')->whereNull('r.deleted_at')->whereNull('r.hidden_at')))
            ->orderByDesc('c.id')->forPage(max(1, $page), self::PAGE + 1)->get();
        $more = $top->count() > self::PAGE;
        $top = $top->take(self::PAGE);
        $replies = $top->isEmpty() ? collect() : $base()->whereIn('c.parent_id', $top->pluck('id'))->whereNull('c.deleted_at')->orderBy('c.id')->get()->groupBy('parent_id');

        return ['items' => $top->map(fn ($c) => ['c' => $c, 'replies' => $replies->get($c->id, collect())->take(50)->all()])->all(), 'has_more' => $more];
    }

    private static function clean(string $body): string
    {
        $body = trim((string) preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x{200E}\x{200F}\x{202A}-\x{202E}]/u', '', $body));
        if ($body === '' || mb_strlen($body) > self::MAX_LENGTH) {
            throw new SocialException('bad_comment');
        }

        return $body;
    }
}
