<?php

namespace App\Domain\Moderation;

use App\Domain\Moderation\Provider\Guard;
use Illuminate\Support\Facades\DB;

/** Numbers for the dashboard widgets. */
final class Stats
{
    /** @return array{flags: array<string, int>, reports: int, actions: list<object>, scan: array<string, array{done: int, total: int}>, providers: array<string, array{used: int, open: bool}>} */
    public function summary(Scanner $scanner): array
    {
        $scan = [];
        $totals = ['video' => DB::table('videos')->whereNull('hidden_at')->count(), 'revision' => DB::table('revisions')->whereNull('hidden_at')->count(),
            'playlist' => DB::table('playlists')->whereNull('hidden_at')->count(), 'profile' => DB::table('users')->whereNull('banned_at')->count(), 'comment' => DB::table('social_comments')->whereNull('hidden_at')->whereNull('deleted_at')->count(), 'roadmap' => DB::table('roadmaps')->where('published', true)->whereNull('hidden_at')->count()];
        foreach ($totals as $type => $total) {
            $scan[$type] = ['done' => DB::table('moderation_scans')->where(['subject_type' => $type, 'signature' => $scanner->expectedSignature($type)])->count(), 'total' => $total];
        }

        return [
            'flags' => DB::table('moderation_flags')->where('status', 'open')->selectRaw('category, count(*) as n')->groupBy('category')->pluck('n', 'category')->map(fn ($n) => (int) $n)->all(),
            'reports' => DB::table('reports')->where('status', 'open')->count(),
            'actions' => DB::table('audit_log')->leftJoin('users', 'users.id', '=', 'audit_log.actor_id')->where(fn ($q) => $q->where('action', 'like', 'content.%')->orWhere('action', 'like', 'moderation.%'))
                ->orderByDesc('audit_log.id')->limit(8)->get(['audit_log.action', 'audit_log.subject_type', 'audit_log.subject_id', 'audit_log.created_at', 'users.name as actor'])->all(),
            'scan' => $scan,
            'providers' => collect(['openai', 'llm', 'youtube'])->mapWithKeys(fn ($p) => [$p => ['used' => Guard::usedToday($p), 'open' => Guard::isOpen($p)]])->all(),
        ];
    }
}
