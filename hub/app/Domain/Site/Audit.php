<?php

namespace App\Domain\Site;

use App\Models\User;
use Illuminate\Support\Facades\DB;

/** Append-only audit trail of every administrative change: who, what, before and after. */
final class Audit
{
    /**
     * @param  array<string, mixed>|null  $before
     * @param  array<string, mixed>|null  $after
     */
    public static function log(?User $actor, string $action, string $subjectType, int|string $subjectId, ?array $before = null, ?array $after = null, ?string $note = null): void
    {
        DB::table('audit_log')->insert([
            'actor_id' => $actor?->id, 'action' => $action, 'subject_type' => $subjectType, 'subject_id' => (string) $subjectId,
            'before' => $before === null ? null : json_encode($before, JSON_UNESCAPED_UNICODE), 'after' => $after === null ? null : json_encode($after, JSON_UNESCAPED_UNICODE),
            'note' => $note === null ? null : mb_substr($note, 0, 500), 'ip' => request()->ip(), 'created_at' => now(),
        ]);
    }
}
