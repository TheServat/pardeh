<?php

namespace App\Domain\Moderation;

use Illuminate\Support\Facades\DB;

/**
 * Files a user report into the review queue. Duplicates are merged, not stored twice: one report per signed-in user and
 * item, one per (hashed) address and item for anonymous reporters. A repeat only raises the item's `repeats` counter, so
 * the queue sees more weight without more rows, and the reporter always gets the same neutral answer.
 */
final class ReportService
{
    public const REASONS = ['wrong', 'irrelevant', 'political', 'adult', 'spam', 'copyright', 'offensive', 'other'];

    /** @param  array{revision_id?: ?int, video_id?: ?int, playlist_id?: ?int, profile_id?: ?int, comment_id?: ?int, roadmap_id?: ?int}  $target */
    public function file(?int $userId, string $ip, array $target, string $reason, ?string $note): void
    {
        $ids = ['revision_id' => (int) ($target['revision_id'] ?? 0), 'video_id' => (int) ($target['video_id'] ?? 0), 'playlist_id' => (int) ($target['playlist_id'] ?? 0), 'profile_id' => (int) ($target['profile_id'] ?? 0), 'comment_id' => (int) ($target['comment_id'] ?? 0), 'roadmap_id' => (int) ($target['roadmap_id'] ?? 0)];
        $ipHash = $userId === null ? hash_hmac('sha256', $ip, (string) config('app.key')) : null;
        $who = $userId !== null ? ['user_id' => $userId] : ['ip_hash' => $ipHash];
        $inserted = DB::table('reports')->insertOrIgnore($ids + $who + ['reason' => $reason, 'note' => $note === null ? null : mb_substr(trim($note), 0, 500), 'created_at' => now(), 'updated_at' => now()]);
        if ($inserted === 0) {
            DB::table('reports')->where($ids + $who)->increment('repeats', 1, ['updated_at' => now()]);
        }
    }
}
