<?php

namespace App\Domain\Roadmaps;

use App\Social\RoadmapSource;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;

/** What the leaderboard needs from the roadmaps: the author's publish facts and the learners of a roadmap. Read only. */
final class RoadmapPointsSource implements RoadmapSource
{
    /** Learners counted per roadmap (a bound, so one huge roadmap cannot make a recompute unbounded). */
    private const MAX_LEARNERS = 5000;

    public function __construct(private readonly RoadmapCatalog $catalog, private readonly RoadmapSubject $subject) {}

    public function published(int $roadmapId): ?array
    {
        $r = $this->catalog->applyVisible(DB::table('roadmaps as r')->leftJoin('users as u', 'u.id', '=', 'r.created_by'))->where('r.id', $roadmapId)->whereNull('u.banned_at')->first(['r.id', 'r.published_at']);
        $owner = $r === null ? null : $this->subject->owner($roadmapId);
        if ($r === null || $owner === null) {
            return null;
        }

        return ['owner' => $owner, 'lessons' => (int) DB::table('roadmap_steps')->where('roadmap_id', $roadmapId)->count(), 'day' => self::day($r->published_at)];
    }

    public function learners(int $roadmapId): array
    {
        $total = (int) DB::table('roadmap_steps')->where('roadmap_id', $roadmapId)->count();
        $owner = $this->subject->owner($roadmapId);
        $rows = DB::table('roadmap_progress as p')->join('users as u', 'u.id', '=', 'p.user_id')->where('p.roadmap_id', $roadmapId)->where('p.done', true)->whereNull('u.banned_at')
            ->when($owner !== null, fn ($q) => $q->where('p.user_id', '!=', $owner))
            ->groupBy('p.user_id')->orderBy('p.user_id')->limit(self::MAX_LEARNERS)->selectRaw('p.user_id, count(*) as n, min(p.created_at) as first_at, max(p.updated_at) as last_at')->get();
        $out = [];
        foreach ($rows as $r) {
            $out[] = ['user' => (int) $r->user_id, 'kind' => 'start', 'day' => self::day($r->first_at)];
            if ($total > 0 && (int) $r->n >= $total) {
                $out[] = ['user' => (int) $r->user_id, 'kind' => 'complete', 'day' => self::day($r->last_at)];
            }
        }

        return $out;
    }

    public function visibleIds(): array
    {
        return $this->catalog->applyVisible(DB::table('roadmaps as r'))->pluck('r.id')->map(fn ($v) => (int) $v)->all();
    }

    private static function day(mixed $at): string
    {
        return CarbonImmutable::parse((string) ($at ?? now()))->setTimezone((string) config('social.timezone'))->toDateString();
    }
}
