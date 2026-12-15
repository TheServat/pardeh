<?php

namespace App\Social;

use App\Domain\Content\DefaultRevisionChanged;
use App\Social\Events\RoadmapChanged;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Writes the leaderboard ledger (`social_points`) live, one idempotent row per earned event (unique per user, kind, item and
 * causer), and rebuilds it from the source tables (`social:aggregate --rebuild`). What counts is defined in config/social.php.
 * Self-reactions earn nothing. Hidden or deleted items stop counting at read time (see Leaderboard), so a restore brings them back.
 */
final class Points
{
    public static function today(): string
    {
        return Period::now()->toDateString();
    }

    private static function dayOf(mixed $timestamp): string
    {
        return CarbonImmutable::parse((string) $timestamp)->setTimezone((string) config('social.timezone'))->toDateString();
    }

    /** A published subtitle or summary: weighted by length and language. */
    public static function forRevision(int $revisionId): void
    {
        $r = DB::table('revisions as r')->join('tracks as t', 't.id', '=', 'r.track_id')->where('r.id', $revisionId)->first(['r.user_id', 'r.size', 'r.created_at', 't.kind', 't.language', 't.video_id']);
        if ($r === null || $r->user_id === null || ! in_array((int) $r->kind, [1, 2], true)) {
            return;
        }
        $cfg = config('social.points');
        $weights = $cfg['language_weight'];
        $weight = (float) ($weights[strtolower(substr((string) $r->language, 0, 2))] ?? $weights['default']);
        $raw = (int) $r->kind === 2 ? (int) $cfg['summary'] : (int) $cfg['revision']['base'] + min((int) $cfg['revision']['max_bonus'], intdiv((int) $r->size, max(1, (int) $cfg['revision']['bytes_per_bonus'])));
        self::put((int) $r->user_id, 'subtitle', (int) $r->kind === 2 ? 'summary' : 'revision', $revisionId, 0, (int) round($raw * $weight), self::dayOf($r->created_at), (int) $r->video_id, $revisionId);
    }

    /** Somebody else's fork became the default of its track. */
    public static function onDefaultChanged(DefaultRevisionChanged $event): void
    {
        $d = DB::table('tracks as t')->join('revisions as r', 'r.id', '=', 't.default_revision_id')->leftJoin('revisions as p', 'p.id', '=', 'r.parent_id')
            ->where('t.id', $event->trackId)->first(['r.id', 'r.user_id', 'p.user_id as parent_user', 't.video_id']);
        if ($d !== null && $d->user_id !== null && $d->parent_user !== null && (int) $d->parent_user !== (int) $d->user_id) {
            self::put((int) $d->user_id, 'subtitle', 'fork', (int) $d->id, 0, (int) config('social.points.fork_default'), self::today(), (int) $d->video_id, (int) $d->id);
        }
    }

    /** A 4 or 5 star vote on a revision by somebody else (the row disappears when the vote is withdrawn or lowered). */
    public static function onVote(int $revisionId, int $voterId, int $stars): void
    {
        $owner = DB::table('revisions')->where('id', $revisionId)->value('user_id');
        if ($owner === null || (int) $owner === $voterId) {
            return;
        }
        if ($stars >= 4) {
            self::put((int) $owner, 'stars', 'star', $revisionId, $voterId, (int) config('social.points.star'), self::today(), 0, $revisionId);
        } else {
            self::forget((int) $owner, 'star', $revisionId, $voterId);
        }
    }

    /** A like or save by somebody else on a revision or a roadmap. */
    public static function onMark(string $kind, string $type, int $id, int $userId, bool $on): void
    {
        $owner = Registry::get($type)->owner($id);
        $map = ['revision' => ['like' => ['stars', 'like', 'like']], 'roadmap' => ['like' => ['roadmap', 'roadmap_like', 'roadmap_like'], 'save' => ['roadmap', 'roadmap_save', 'roadmap_save']]];
        $rule = $map[$type][$kind] ?? null;
        if ($rule === null || $owner === null || $owner === $userId) {
            return;   // saves of revisions earn nothing; self-reactions never do
        }
        $on ? self::put($owner, $rule[0], $rule[1], $id, $userId, (int) config('social.points.'.$rule[2]), self::today(), 0, $type === 'revision' ? $id : 0)
            : self::forget($owner, $rule[1], $id, $userId);
    }

    /** Recomputes every ledger row of a roadmap (publish, learners) or removes them when it is no longer visible. Idempotent. */
    public static function roadmap(RoadmapChanged|int $event): void
    {
        $id = $event instanceof RoadmapChanged ? $event->roadmapId : $event;
        $source = app(RoadmapSource::class);
        $facts = $source->published($id);
        // One transaction: a reader never sees the rows half rebuilt, and two events for the same roadmap converge on the same rows.
        DB::transaction(function () use ($id, $source, $facts): void {
            DB::table('social_points')->where('ref_id', $id)->whereIn('kind', ['roadmap_publish', 'roadmap_start', 'roadmap_complete'])->delete();
            if ($facts !== null) {
                self::putRoadmap($id, $source, $facts);
            }
        });
    }

    /** @param array{owner: int, lessons: int, day: string} $facts */
    private static function putRoadmap(int $id, RoadmapSource $source, array $facts): void
    {
        $cfg = config('social.points');
        self::put($facts['owner'], 'roadmap', 'roadmap_publish', $id, 0, (int) $cfg['roadmap_publish']['base'] + min((int) $cfg['roadmap_publish']['max_lessons'], $facts['lessons']) * (int) $cfg['roadmap_publish']['per_lesson'], $facts['day'], 0, 0);
        foreach ($source->learners($id) as $l) {
            if ($l['user'] !== $facts['owner']) {
                self::put($facts['owner'], 'roadmap', $l['kind'] === 'complete' ? 'roadmap_complete' : 'roadmap_start', $id, $l['user'], (int) $cfg['roadmap_'.($l['kind'] === 'complete' ? 'complete' : 'start')], $l['day'], 0, 0);
            }
        }
    }

    /** Rebuilds the ledger of the last `$days` days from the tables of record. Safe to repeat: every row has a unique key. */
    public static function rebuild(int $days): int
    {
        $since = now()->subDays($days);
        $n = 0;
        foreach (DB::table('revisions')->where('created_at', '>=', $since)->whereNotNull('user_id')->pluck('id') as $id) {
            self::forRevision((int) $id);
            $n++;
        }
        foreach (DB::table('votes')->join('revisions', 'revisions.id', '=', 'votes.revision_id')->where('votes.updated_at', '>=', $since)->get(['votes.revision_id', 'votes.user_id', 'votes.stars']) as $v) {
            self::onVote((int) $v->revision_id, (int) $v->user_id, (int) $v->stars);
            $n++;
        }
        foreach (DB::table('social_marks')->where('created_at', '>=', $since)->whereIn('subject_type', ['revision', 'roadmap'])->get() as $m) {
            if (Registry::has($m->subject_type)) {
                self::onMark($m->kind, $m->subject_type, (int) $m->subject_id, (int) $m->user_id, true);
                $n++;
            }
        }
        foreach (DB::table('tracks')->whereNotNull('default_revision_id')->where('updated_at', '>=', $since)->pluck('id') as $trackId) {
            self::onDefaultChanged(new DefaultRevisionChanged((int) $trackId));
        }
        foreach (app(RoadmapSource::class)->visibleIds() as $rid) {
            self::roadmap($rid);
        }

        return $n;
    }

    private static function put(int $userId, string $grp, string $kind, int $ref, int $ref2, int $pts, string $day, int $videoId, int $revisionId): void
    {
        if ($pts <= 0) {
            return;
        }
        DB::table('social_points')->upsert([['user_id' => $userId, 'grp' => $grp, 'kind' => $kind, 'ref_id' => $ref, 'ref2' => $ref2, 'video_id' => $videoId, 'revision_id' => $revisionId, 'day' => $day, 'pts' => $pts]],
            ['user_id', 'kind', 'ref_id', 'ref2'], ['grp', 'video_id', 'revision_id', 'day', 'pts']);
        self::requestRefresh();
    }

    private static function forget(int $userId, string $kind, int $ref, int $ref2): void
    {
        DB::table('social_points')->where(['user_id' => $userId, 'kind' => $kind, 'ref_id' => $ref, 'ref2' => $ref2])->delete();
        self::requestRefresh();
    }

    /** The cheap live update: queue one aggregation of the current periods, at most once per minute however many events arrive. */
    private static function requestRefresh(): void
    {
        if (Cache::add('social:aggregate:requested', 1, (int) config('social.aggregate_every_seconds'))) {
            \App\Jobs\AggregateLeaderboard::dispatch()->afterCommit();
        }
    }
}
