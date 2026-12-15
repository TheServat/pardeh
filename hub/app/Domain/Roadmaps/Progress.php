<?php

namespace App\Domain\Roadmaps;

use App\Social\Events\RoadmapChanged;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;

/** Per-user step progress. Writes are idempotent and last-writer-wins on the client timestamp. */
final class Progress
{
    /** @return array{done: list<int>, total: int} */
    public function forRoadmap(int $userId, int $roadmapId): array
    {
        return [
            'done' => DB::table('roadmap_progress')->where('user_id', $userId)->where('roadmap_id', $roadmapId)->where('done', true)->pluck('step_id')->map(fn ($i) => (int) $i)->all(),
            'total' => DB::table('roadmap_steps')->where('roadmap_id', $roadmapId)->count(),
        ];
    }

    /**
     * Done/total per roadmap for the progress rings.
     *
     * @param  list<int>  $roadmapIds
     * @return array<int, array{done: int, total: int}>
     */
    public function summary(int $userId, array $roadmapIds): array
    {
        $done = DB::table('roadmap_progress')->where('user_id', $userId)->where('done', true)->whereIn('roadmap_id', $roadmapIds)->groupBy('roadmap_id')->selectRaw('roadmap_id, count(*) as n')->pluck('n', 'roadmap_id');
        $total = DB::table('roadmap_steps')->whereIn('roadmap_id', $roadmapIds)->groupBy('roadmap_id')->selectRaw('roadmap_id, count(*) as n')->pluck('n', 'roadmap_id');
        $out = [];
        foreach ($roadmapIds as $id) {
            $out[$id] = ['done' => (int) ($done[$id] ?? 0), 'total' => (int) ($total[$id] ?? 0)];
        }

        return $out;
    }

    /**
     * Marks a step done or not done. Repeating the same call changes nothing; an older client timestamp never beats a newer stored one.
     *
     * @return bool false when the step does not exist or its roadmap is not visible
     */
    public function set(int $userId, int $stepId, bool $done, ?int $clientTs, RoadmapCatalog $catalog): bool
    {
        $step = DB::table('roadmap_steps')->where('id', $stepId)->first(['id', 'roadmap_id']);
        if ($step === null || ! $catalog->applyVisible(DB::table('roadmaps as r'))->where('r.id', $step->roadmap_id)->exists()) {
            return false;
        }
        $ts = $clientTs ?? (int) (microtime(true) * 1000);
        $changed = DB::transaction(function () use ($userId, $step, $done, $ts): bool {
            $now = now();
            $before = $this->standing($userId, (int) $step->roadmap_id);
            DB::table('roadmap_progress')->insertOrIgnore(['user_id' => $userId, 'step_id' => $step->id, 'roadmap_id' => $step->roadmap_id, 'done' => false, 'client_ts' => 0, 'created_at' => $now, 'updated_at' => $now]);
            // Single conditional UPDATE: concurrent or late writes with an older timestamp match no row.
            DB::table('roadmap_progress')->where('user_id', $userId)->where('step_id', $step->id)->where('client_ts', '<=', $ts)->update(['done' => $done, 'client_ts' => $ts, 'updated_at' => $now]);
            $learners = DB::table('roadmap_progress')->where('roadmap_id', $step->roadmap_id)->where('done', true)->distinct()->count('user_id');
            DB::table('roadmaps')->where('id', $step->roadmap_id)->update(['learners_count' => $learners]);

            return $before !== $this->standing($userId, (int) $step->roadmap_id);
        });
        if ($changed) {
            Event::dispatch(new RoadmapChanged((int) $step->roadmap_id));   // the owner earns for a learner who starts or completes, not for every tick
        }

        return true;
    }

    /** 0 = nothing done, 1 = started, 2 = completed: the only changes the leaderboard cares about. */
    private function standing(int $userId, int $roadmapId): int
    {
        $done = DB::table('roadmap_progress')->where('user_id', $userId)->where('roadmap_id', $roadmapId)->where('done', true)->count();
        if ($done === 0) {
            return 0;
        }

        return $done >= DB::table('roadmap_steps')->where('roadmap_id', $roadmapId)->count() ? 2 : 1;
    }

    /**
     * "For you": roadmaps close to what the user already learns (shared tags and categories), not finished yet; popular ones when there is no history.
     *
     * @return list<int>
     */
    public function forYou(int $userId, RoadmapCatalog $catalog, int $limit = 12): array
    {
        $mine = DB::table('roadmap_progress')->where('user_id', $userId)->where('done', true)->distinct()->pluck('roadmap_id')->all();
        $tags = $mine === [] ? [] : DB::table('roadmap_tags')->whereIn('roadmap_id', $mine)->pluck('tag')->all();
        $cats = $mine === [] ? [] : DB::table('roadmaps')->whereIn('id', $mine)->whereNotNull('category_id')->pluck('category_id')->all();
        $summary = $mine === [] ? [] : $this->summary($userId, array_map('intval', $mine));
        $finished = array_keys(array_filter($summary, fn ($s) => $s['total'] > 0 && $s['done'] >= $s['total']));
        $pool = $catalog->applyVisible(DB::table('roadmaps as r'))->whereNotIn('r.id', $finished ?: [0])->orderByDesc('r.learners_count')->limit(200)->get(['r.id', 'r.category_id', 'r.learners_count', 'r.featured']);
        $theirTags = DB::table('roadmap_tags')->whereIn('roadmap_id', $pool->pluck('id'))->get()->groupBy('roadmap_id');
        $scored = [];
        foreach ($pool as $r) {
            $shared = count(array_intersect($tags, $theirTags[$r->id]?->pluck('tag')->all() ?? []));
            $scored[(int) $r->id] = $shared * 2 + (in_array($r->category_id, $cats) ? 1.5 : 0) + (in_array($r->id, $mine) ? 3 : 0) + log(1 + $r->learners_count) * 0.3 + ($r->featured ? 0.5 : 0);
        }
        arsort($scored);

        return array_slice(array_keys($scored), 0, $limit);
    }
}
