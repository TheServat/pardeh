<?php

namespace App\Domain\Admin;

use App\Domain\Content\DefaultSelector;
use App\Domain\Site\Audit;
use App\Domain\Site\Settings;
use App\Models\User;
use Illuminate\Support\Facades\DB;
use InvalidArgumentException;

/** Hide or restore public content and close reports. Every action is audited with the before state. */
final class Moderation
{
    private const TABLES = ['revision' => 'revisions', 'video' => 'videos', 'playlist' => 'playlists'];

    public function __construct(private readonly DefaultSelector $selector) {}

    public function setHidden(User $actor, string $type, int $id, bool $hidden, ?int $reportId = null): void
    {
        $table = self::TABLES[$type] ?? throw new InvalidArgumentException('Unknown content type');
        DB::transaction(function () use ($actor, $type, $table, $id, $hidden, $reportId): void {
            $row = DB::table($table)->where('id', $id)->lockForUpdate()->first();
            if ($row === null) {
                throw new InvalidArgumentException('Content not found');
            }
            DB::table($table)->where('id', $id)->update(['hidden_at' => $hidden ? now() : null]);
            if ($type === 'revision') {
                $this->selector->recompute((int) $row->track_id);   // the default may have been the hidden revision
            }
            if ($reportId !== null) {
                DB::table('reports')->where('id', $reportId)->update(['status' => 'actioned', 'handled_by' => $actor->id, 'updated_at' => now()]);
            }
            Audit::log($actor, $hidden ? 'content.hide' : 'content.restore', $type, $id, ['hidden_at' => $row->hidden_at], ['hidden_at' => $hidden ? 'now' : null]);
        });
        Settings::bump();
    }

    public function dismiss(User $actor, int $reportId): void
    {
        DB::table('reports')->where('id', $reportId)->where('status', 'open')->update(['status' => 'dismissed', 'handled_by' => $actor->id, 'updated_at' => now()]);
        Audit::log($actor, 'report.dismiss', 'report', $reportId);
    }
}
