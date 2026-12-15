<?php

namespace App\Domain\Roadmaps;

use App\Domain\Site\Audit;
use App\Social\Events\RoadmapChanged;
use App\Models\Track;
use App\Models\User;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Str;

/**
 * Every write to roadmaps, shared by the admin and the user editor. Rules enforced here, not in controllers:
 *  - authorization (RoadmapAccess), every change audited;
 *  - optimistic locking: each change names the roadmap version it was based on; the row is locked FOR UPDATE, a stale
 *    version throws VersionConflict and nothing is written; every successful change bumps the version;
 *  - all network I/O (YouTube lookup) happens before the transaction opens.
 */
final class RoadmapBuilder
{
    public function __construct(private readonly RoadmapIndexer $indexer, private readonly YoutubeMeta $youtube, private readonly SubtitleChoices $subtitles, private readonly RoadmapModeration $moderation) {}

    // ---- roadmaps --------------------------------------------------------------------------------------------

    /** @param  array<string, mixed>  $d validated fields */
    public function create(User $actor, array $d, bool $official): int
    {
        if ($actor->isBanned() || ($official && ! $actor->isAdmin())) {
            throw new RoadmapForbidden('create');
        }

        return DB::transaction(function () use ($actor, $d, $official): int {
            if (! $official) {
                // The author row lock serialises concurrent creates by one user so the cap cannot be raced past.
                DB::table('users')->where('id', $actor->id)->lockForUpdate()->first();
                if (DB::table('roadmaps')->where('created_by', $actor->id)->where('origin', 'community')->count() >= (int) config('roadmaps.limits.user_roadmaps')) {
                    throw new RoadmapInvalid('too_many_roadmaps');
                }
            }
            $fields = $this->fields($d);
            $id = (int) DB::table('roadmaps')->insertGetId($fields + [
                'slug' => $this->slug((string) (($d['title_en'] ?? '') ?: ($d['title_fa'] ?? ''))), 'origin' => $official ? 'official' : 'community', 'published' => false, 'featured' => false, 'version' => 1,
                'sort_order' => 0, 'learners_count' => 0, 'created_by' => $actor->id, 'updated_by' => $actor->id, 'created_at' => now(), 'updated_at' => now(),
            ]);
            $this->syncPrerequisites($id, (array) ($d['prerequisites'] ?? []));
            $this->indexer->reindex($id);
            Audit::log($actor, 'roadmap.create', 'roadmap', $id, null, ['origin' => $official ? 'official' : 'community', 'title' => ($d['title_en'] ?? '') ?: ($d['title_fa'] ?? '')]);

            return $id;
        });
    }

    /**
     * @param  array<string, mixed>  $d
     * @return int the new version
     */
    public function update(User $actor, int $id, int $version, array $d): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.update', function () use ($actor, $d, $id): void {
            DB::table('roadmaps')->where('id', $id)->update($this->fields($d));
            if (array_key_exists('prerequisites', $d)) {
                $this->syncPrerequisites($id, (array) $d['prerequisites']);
            }
            if ($actor->isAdmin() && array_key_exists('featured', $d)) {
                DB::table('roadmaps')->where('id', $id)->update(['featured' => (bool) $d['featured']]);
            }
        });
    }

    /**
     * @param  array<string, mixed>  $d
     * @return array<string, mixed>
     */
    private function fields(array $d): array
    {
        $categoryId = ($d['category_id'] ?? null) ?: null;
        if ($categoryId !== null && ! DB::table('roadmap_categories')->where('id', $categoryId)->exists()) {
            throw new RoadmapInvalid('bad_category');
        }
        if (($d['cover_url'] ?? null) && Markdown::safeUrl((string) $d['cover_url']) === null) {
            throw new RoadmapInvalid('bad_url');
        }
        $tags = array_slice(array_values(array_unique(array_filter(array_map(fn ($t) => mb_substr(trim((string) $t), 0, 40), (array) ($d['tags'] ?? []))))), 0, 12);
        if (! in_array($d['level'] ?? 'beginner', config('roadmaps.levels'), true)) {
            throw new RoadmapInvalid('bad_level');
        }
        if (trim((string) ($d['title_fa'] ?? '')) === '' && trim((string) ($d['title_en'] ?? '')) === '') {
            throw new RoadmapInvalid('title_required');
        }
        $hours = $d['estimated_hours'] ?? null;

        return [
            'category_id' => $categoryId, 'title_fa' => trim((string) ($d['title_fa'] ?? '')), 'title_en' => trim((string) ($d['title_en'] ?? '')),
            'summary_fa' => $d['summary_fa'] ?? null, 'summary_en' => $d['summary_en'] ?? null, 'description_fa' => $d['description_fa'] ?? null, 'description_en' => $d['description_en'] ?? null,
            'level' => $d['level'] ?? 'beginner', 'estimated_hours' => $hours === null || $hours === '' ? null : (int) $hours,
            'cover_url' => ($d['cover_url'] ?? null) ?: null, 'tags' => json_encode($tags, JSON_UNESCAPED_UNICODE), 'suggested_category' => ($d['suggested_category'] ?? null) ? mb_substr((string) $d['suggested_category'], 0, 150) : null,
        ];
    }

    /** @param  array<int, mixed>  $ids */
    private function syncPrerequisites(int $id, array $ids): void
    {
        $ids = array_values(array_unique(array_filter(array_map('intval', $ids), fn ($i) => $i > 0 && $i !== $id)));
        $ids = array_slice(DB::table('roadmaps')->whereIn('id', $ids ?: [0])->pluck('id')->map(fn ($i) => (int) $i)->all(), 0, 8);
        // no cycles: nothing required (transitively) may require this roadmap
        $seen = [];
        $queue = $ids;
        while ($queue !== []) {
            $cur = array_shift($queue);
            if ($cur === $id) {
                throw new RoadmapInvalid('prerequisite_cycle');
            }
            if (isset($seen[$cur])) {
                continue;
            }
            $seen[$cur] = true;
            array_push($queue, ...DB::table('roadmap_prerequisites')->where('roadmap_id', $cur)->pluck('requires_id')->map(fn ($i) => (int) $i)->all());
        }
        DB::table('roadmap_prerequisites')->where('roadmap_id', $id)->delete();
        foreach ($ids as $i => $req) {
            DB::table('roadmap_prerequisites')->insert(['roadmap_id' => $id, 'requires_id' => $req, 'sort_order' => $i]);
        }
    }

    private function slug(string $title): string
    {
        $base = Str::limit(Str::slug($title), 80, '') ?: 'roadmap';
        if (in_array($base, ['c', 'suggest', 'me', 'my', 'search'], true)) {
            $base .= '-roadmap';   // these words are routes under /learn
        }
        $slug = $base;
        for ($i = 2; DB::table('roadmaps')->where('slug', $slug)->exists(); $i++) {
            $slug = $base.'-'.$i;
        }

        return $slug;   // the unique index settles a concurrent duplicate: that insert fails and the user retries
    }

    // ---- sections and steps ----------------------------------------------------------------------------------

    /** @param  array<string, mixed>  $d */
    public function addSection(User $actor, int $id, int $version, array $d): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.section.add', function () use ($actor, $d, $id): void {
            if (! $actor->isAdmin() && DB::table('roadmap_sections')->where('roadmap_id', $id)->count() >= (int) config('roadmaps.limits.user_sections')) {
                throw new RoadmapInvalid('too_many_sections');
            }
            DB::table('roadmap_sections')->insert($this->sectionFields($d) + ['roadmap_id' => $id, 'sort_order' => (int) DB::table('roadmap_sections')->where('roadmap_id', $id)->max('sort_order') + 1, 'created_at' => now(), 'updated_at' => now()]);
        });
    }

    /** @param  array<string, mixed>  $d */
    public function updateSection(User $actor, int $id, int $version, int $sectionId, array $d): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.section.update', function () use ($id, $sectionId, $d): void {
            $n = DB::table('roadmap_sections')->where('id', $sectionId)->where('roadmap_id', $id)->update($this->sectionFields($d) + ['updated_at' => now()]);
            if ($n === 0) {
                throw new RoadmapInvalid('not_found');
            }
        });
    }

    public function deleteSection(User $actor, int $id, int $version, int $sectionId): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.section.delete', function () use ($id, $sectionId): void {
            DB::table('roadmap_sections')->where('id', $sectionId)->where('roadmap_id', $id)->delete();
        });
    }

    /**
     * @param  array<string, mixed>  $d
     * @return array<string, mixed>
     */
    private function sectionFields(array $d): array
    {
        $fa = trim((string) ($d['title_fa'] ?? ''));
        $en = trim((string) ($d['title_en'] ?? ''));
        if ($fa === '' && $en === '') {
            throw new RoadmapInvalid('title_required');
        }

        return ['title_fa' => $fa, 'title_en' => $en, 'description_fa' => $d['description_fa'] ?? null, 'description_en' => $d['description_en'] ?? null];
    }

    /** Adds a lesson from a pasted YouTube link. The oEmbed lookup runs first, outside the transaction. */
    public function addStep(User $actor, int $id, int $version, int $sectionId, string $link): int
    {
        $yt = YoutubeMeta::id($link) ?? throw new RoadmapInvalid('bad_youtube');
        $meta = $this->youtube->fetch($yt);
        $videoId = $this->subtitles->videoId($yt);

        return $this->mutate($actor, $id, $version, 'roadmap.step.add', function () use ($actor, $id, $sectionId, $yt, $meta, $videoId): void {
            if (! DB::table('roadmap_sections')->where('id', $sectionId)->where('roadmap_id', $id)->exists()) {
                throw new RoadmapInvalid('not_found');
            }
            $cap = (int) config('roadmaps.limits.'.($actor->isAdmin() ? 'admin_steps' : 'user_steps'));
            if (DB::table('roadmap_steps')->where('roadmap_id', $id)->count() >= $cap) {
                throw new RoadmapInvalid('too_many_steps', ['max' => $cap]);
            }
            $defaults = $videoId === null ? [] : $this->defaultRevisions($videoId);
            DB::table('roadmap_steps')->insert([
                'roadmap_id' => $id, 'section_id' => $sectionId, 'sort_order' => (int) DB::table('roadmap_steps')->where('section_id', $sectionId)->max('sort_order') + 1, 'youtube_id' => $yt,
                'yt_title' => $meta['title'], 'yt_channel' => $meta['channel'], 'duration_s' => $meta['duration_s'],
                'video_id' => $videoId, 'rev_en_id' => $defaults['en'] ?? null, 'rev_fa_id' => $defaults['fa'] ?? null, 'created_at' => now(), 'updated_at' => now(),
            ]);
        });
    }

    /** @return array<string, int> language => the track's current default revision (the starting pick; the editor can change it) */
    private function defaultRevisions(int $videoId): array
    {
        $out = [];
        foreach (DB::table('tracks')->where('video_id', $videoId)->where('kind', Track::SUBTITLE)->whereIn('language', SubtitleChoices::LANGS)->whereNotNull('default_revision_id')->get(['language', 'default_revision_id']) as $t) {
            if ($this->subtitles->belongs((int) $t->default_revision_id, $videoId, $t->language)) {
                $out[$t->language] = (int) $t->default_revision_id;
            }
        }

        return $out;
    }

    /** @param  array<string, mixed>  $d */
    public function updateStep(User $actor, int $id, int $version, int $stepId, array $d): int
    {
        $refresh = null;
        $yt = DB::table('roadmap_steps')->where('id', $stepId)->where('roadmap_id', $id)->value('youtube_id');
        if ($yt !== null && ! empty($d['refresh'])) {
            $refresh = $this->youtube->fetch((string) $yt);
        }

        return $this->mutate($actor, $id, $version, 'roadmap.step.update', function () use ($id, $stepId, $d, $refresh): void {
            $step = DB::table('roadmap_steps')->where('id', $stepId)->where('roadmap_id', $id)->first() ?? throw new RoadmapInvalid('not_found');
            $upd = [];
            foreach (['title_fa', 'title_en', 'notes_fa', 'notes_en', 'practice_fa', 'practice_en'] as $f) {
                if (array_key_exists($f, $d)) {
                    $upd[$f] = ($d[$f] ?? '') === '' ? null : (string) $d[$f];
                }
            }
            if (array_key_exists('duration_s', $d)) {
                $upd['duration_s'] = ($d['duration_s'] ?? '') === '' ? null : max(0, (int) $d['duration_s']);
            }
            if (array_key_exists('links', $d)) {
                $upd['links'] = json_encode($this->links((array) $d['links']), JSON_UNESCAPED_UNICODE);
            }
            foreach (SubtitleChoices::LANGS as $l) {
                $key = 'rev_'.$l.'_id';
                if (array_key_exists($key, $d)) {
                    $rev = ($d[$key] ?? null) === null || $d[$key] === '' ? null : (int) $d[$key];
                    if ($rev !== null && ($step->video_id === null || ! $this->subtitles->belongs($rev, (int) $step->video_id, $l))) {
                        throw new RoadmapInvalid('bad_revision');
                    }
                    $upd[$key] = $rev;
                }
            }
            if ($refresh !== null) {
                $upd += ['yt_title' => $refresh['title'] ?? $step->yt_title, 'yt_channel' => $refresh['channel'] ?? $step->yt_channel, 'duration_s' => $refresh['duration_s'] ?? $step->duration_s];
                $upd['video_id'] = $this->subtitles->videoId($step->youtube_id);
            }
            if ($upd !== []) {
                DB::table('roadmap_steps')->where('id', $stepId)->update($upd + ['updated_at' => now()]);
            }
        });
    }

    /**
     * @param  array<int, mixed>  $raw
     * @return list<array{label: string, url: string}>
     */
    private function links(array $raw): array
    {
        $out = [];
        foreach (array_slice($raw, 0, 8) as $l) {
            if (! is_array($l) || trim((string) ($l['url'] ?? '')) === '') {
                continue;
            }
            $url = Markdown::safeUrl((string) $l['url']) ?? throw new RoadmapInvalid('bad_url');
            $out[] = ['label' => mb_substr(trim((string) ($l['label'] ?? '')) ?: (string) parse_url($url, PHP_URL_HOST), 0, 80), 'url' => $url];
        }

        return $out;
    }

    public function deleteStep(User $actor, int $id, int $version, int $stepId): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.step.delete', function () use ($id, $stepId): void {
            DB::table('roadmap_steps')->where('id', $stepId)->where('roadmap_id', $id)->delete();
        });
    }

    /** @param  list<int>  $ids all section ids in the new order */
    public function reorderSections(User $actor, int $id, int $version, array $ids): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.section.reorder', function () use ($id, $ids): void {
            $this->assertSameSet(DB::table('roadmap_sections')->where('roadmap_id', $id)->pluck('id')->map(fn ($i) => (int) $i)->all(), $ids);
            foreach (array_values($ids) as $pos => $sid) {
                DB::table('roadmap_sections')->where('id', (int) $sid)->update(['sort_order' => $pos]);
            }
        });
    }

    /** @param  array<int, list<int>>  $map section id => step ids in order; steps may move between sections */
    public function reorderSteps(User $actor, int $id, int $version, array $map): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.step.reorder', function () use ($id, $map): void {
            $sections = DB::table('roadmap_sections')->where('roadmap_id', $id)->pluck('id')->map(fn ($i) => (int) $i)->all();
            $all = [];
            foreach ($map as $sid => $ids) {
                if (! in_array((int) $sid, $sections, true)) {
                    throw new RoadmapInvalid('not_found');
                }
                array_push($all, ...array_map('intval', $ids));
            }
            $this->assertSameSet(DB::table('roadmap_steps')->where('roadmap_id', $id)->pluck('id')->map(fn ($i) => (int) $i)->all(), $all);
            foreach ($map as $sid => $ids) {
                foreach (array_values($ids) as $pos => $stepId) {
                    DB::table('roadmap_steps')->where('id', (int) $stepId)->update(['section_id' => (int) $sid, 'sort_order' => $pos]);
                }
            }
        });
    }

    /**
     * @param  list<int>  $a
     * @param  array<int, mixed>  $b
     */
    private function assertSameSet(array $a, array $b): void
    {
        $b = array_map('intval', $b);
        sort($a);
        sort($b);
        if ($a !== $b) {
            throw new RoadmapInvalid('order_mismatch');
        }
    }

    // ---- lifecycle -------------------------------------------------------------------------------------------

    public function publish(User $actor, int $id, int $version): int
    {
        $first = false;
        $new = $this->mutate($actor, $id, $version, 'roadmap.publish', function (object $r) use ($actor, $id, &$first): void {
            if ($r->hidden_at !== null && ! $actor->isAdmin()) {
                throw new RoadmapInvalid('hidden');
            }
            if (trim($r->title_fa) === '' && trim($r->title_en) === '') {
                throw new RoadmapInvalid('title_required');
            }
            if (! DB::table('roadmap_steps')->where('roadmap_id', $id)->exists()) {
                throw new RoadmapInvalid('needs_steps');
            }
            if ($r->origin === 'community') {
                $this->assertMayPublish($actor);
                $this->assertModeration($actor, $id, true);
            }
            $first = ! $r->published;
            DB::table('roadmaps')->where('id', $id)->update(['published' => true, 'published_at' => $r->published_at ?? now()]);
        });
        if ($first) {
            $row = DB::table('roadmaps')->where('id', $id)->first(['created_by', 'origin']);
            Event::dispatch(new RoadmapPublished($id, $row->created_by === null ? null : (int) $row->created_by, (string) $row->origin));
        }

        return $new;
    }

    public function unpublish(User $actor, int $id, int $version): int
    {
        return $this->mutate($actor, $id, $version, 'roadmap.unpublish', function () use ($id): void {
            DB::table('roadmaps')->where('id', $id)->update(['published' => false]);
        });
    }

    /** New accounts wait, and publishing is capped per rolling day (counted from the audit log, so unpublish/publish loops do not help). */
    private function assertMayPublish(User $actor): void
    {
        if ($actor->isAdmin()) {
            return;
        }
        $hours = (int) config('roadmaps.limits.user_min_account_hours');
        if ($actor->created_at !== null && $actor->created_at->gt(now()->subHours($hours))) {
            throw new RoadmapInvalid('account_too_new', ['hours' => $hours]);
        }
        $max = (int) config('roadmaps.limits.user_publish_per_day');
        if (DB::table('audit_log')->where('actor_id', $actor->id)->where('action', 'roadmap.publish')->where('created_at', '>=', now()->subDay())->count() >= $max) {
            throw new RoadmapInvalid('publish_limit', ['max' => $max]);
        }
    }

    /**
     * Runs the moderation seam over all user text. reject always throws (the change is rolled back). hold refuses to publish;
     * on a live roadmap it unpublishes it for review instead.
     */
    private function assertModeration(User $actor, int $id, bool $publishing): void
    {
        $res = $this->moderation->check($this->texts($id), $actor);
        if ($res['verdict'] === 'reject') {
            throw new RoadmapInvalid('rejected', ['reason' => (string) ($res['reason'] ?? '')]);
        }
        if ($res['verdict'] === 'hold') {
            if ($publishing) {
                throw new RoadmapInvalid('held_for_review');
            }
            DB::table('roadmaps')->where('id', $id)->update(['published' => false, 'hidden_reason' => mb_substr('held: '.($res['reason'] ?? ''), 0, 300)]);
        }
    }

    /** @return list<string> every piece of author-written text */
    public function texts(int $id): array
    {
        $r = DB::table('roadmaps')->where('id', $id)->first();
        $texts = [$r->title_fa, $r->title_en, $r->summary_fa, $r->summary_en, $r->description_fa, $r->description_en, $r->suggested_category, ...(json_decode((string) $r->tags, true) ?: [])];
        foreach (DB::table('roadmap_sections')->where('roadmap_id', $id)->get() as $s) {
            array_push($texts, $s->title_fa, $s->title_en, $s->description_fa, $s->description_en);
        }
        foreach (DB::table('roadmap_steps')->where('roadmap_id', $id)->get() as $s) {
            array_push($texts, $s->title_fa, $s->title_en, $s->notes_fa, $s->notes_en, $s->practice_fa, $s->practice_en);
            foreach (json_decode((string) $s->links, true) ?: [] as $l) {
                $texts[] = (string) ($l['label'] ?? '');
            }
        }

        return array_values(array_filter(array_map('strval', $texts), fn ($t) => trim($t) !== ''));
    }

    public function delete(User $actor, int $id): void
    {
        DB::transaction(function () use ($actor, $id): void {
            $r = DB::table('roadmaps')->where('id', $id)->lockForUpdate()->first() ?? throw new RoadmapInvalid('not_found');
            RoadmapAccess::assertEdit($actor, $r);
            $this->remove($actor, $r);
        });
        Event::dispatch(new RoadmapChanged($id));   // the ledger rows of a deleted roadmap disappear
    }

    /** Deletes the row and everything the social module keeps about it (reactions, counters, comments, notifications). Caller holds the lock. */
    public function remove(?User $actor, object $r): void
    {
        $id = (int) $r->id;
        DB::table('roadmaps')->where('id', $id)->delete();
        foreach (['social_marks', 'social_counters', 'social_comments', 'social_notifications'] as $table) {
            DB::table($table)->where(['subject_type' => 'roadmap', 'subject_id' => $id])->delete();
        }
        Audit::log($actor, 'roadmap.delete', 'roadmap', $id, ['title' => $r->title_en ?: $r->title_fa, 'origin' => $r->origin, 'created_by' => $r->created_by]);
    }

    /** Copies a roadmap as a new draft owned by the actor. Users can copy only what they may edit. */
    public function duplicate(User $actor, int $id): int
    {
        return DB::transaction(function () use ($actor, $id): int {
            $r = DB::table('roadmaps')->where('id', $id)->first() ?? throw new RoadmapInvalid('not_found');
            RoadmapAccess::assertEdit($actor, $r);
            $official = $actor->isAdmin() && $r->origin === 'official';
            $new = $this->create($actor, ['title_fa' => $r->title_fa === '' ? '' : $r->title_fa.' (کپی)', 'title_en' => $r->title_en === '' ? '' : $r->title_en.' (copy)', 'summary_fa' => $r->summary_fa, 'summary_en' => $r->summary_en,
                'description_fa' => $r->description_fa, 'description_en' => $r->description_en, 'level' => $r->level, 'estimated_hours' => $r->estimated_hours, 'cover_url' => $r->cover_url,
                'tags' => json_decode((string) $r->tags, true) ?: [], 'category_id' => $r->category_id, 'prerequisites' => DB::table('roadmap_prerequisites')->where('roadmap_id', $id)->pluck('requires_id')->all()], $official);
            foreach (DB::table('roadmap_sections')->where('roadmap_id', $id)->orderBy('sort_order')->get() as $s) {
                $sid = (int) DB::table('roadmap_sections')->insertGetId(['roadmap_id' => $new, 'title_fa' => $s->title_fa, 'title_en' => $s->title_en, 'description_fa' => $s->description_fa, 'description_en' => $s->description_en, 'sort_order' => $s->sort_order, 'created_at' => now(), 'updated_at' => now()]);
                foreach (DB::table('roadmap_steps')->where('section_id', $s->id)->orderBy('sort_order')->get() as $st) {
                    $copy = (array) $st;
                    unset($copy['id']);
                    DB::table('roadmap_steps')->insert(['roadmap_id' => $new, 'section_id' => $sid, 'created_at' => now(), 'updated_at' => now()] + $copy);
                }
            }
            $this->indexer->reindex($new);
            Audit::log($actor, 'roadmap.duplicate', 'roadmap', $new, null, ['from' => $id]);

            return $new;
        });
    }

    // ---- admin and moderator actions -------------------------------------------------------------------------

    public function setFeatured(User $actor, int $id, bool $featured): void
    {
        RoadmapAccess::assertAdmin($actor);
        $this->flagChange($actor, $id, 'roadmap.feature', ['featured' => $featured]);
    }

    /** Hides (or restores) a roadmap from every public surface. Moderators and admins. */
    public function setHidden(User $actor, int $id, bool $hidden, ?string $reason = null): void
    {
        if (! RoadmapAccess::canModerate($actor)) {
            throw new RoadmapForbidden('moderate');
        }
        $this->hide($actor, $id, $hidden, $reason);
    }

    /**
     * The single hide path of a roadmap, also used by the content moderation module (staff actions, the automatic hide). It does no
     * permission check: callers decide who may. Idempotent; the row lock serialises two moderators.
     */
    public function hide(?User $actor, int $id, bool $hidden, ?string $reason = null): void
    {
        $this->flagChange($actor, $id, $hidden ? 'roadmap.hide' : 'roadmap.unhide', ['hidden_at' => $hidden ? now() : null, 'hidden_reason' => $hidden ? mb_substr((string) $reason, 0, 300) : null]);
        Event::dispatch(new RoadmapChanged($id));
    }

    /** A community roadmap becomes official; the author stays in created_by and is credited on every surface. */
    public function promote(User $actor, int $id): void
    {
        RoadmapAccess::assertAdmin($actor);
        $this->flagChange($actor, $id, 'roadmap.promote', ['origin' => 'official', 'promoted_by' => $actor->id, 'promoted_at' => now()], function (object $r): void {
            if ($r->origin !== 'community') {
                throw new RoadmapInvalid('already_official');
            }
        });
    }

    /** @param  array<string, mixed>  $changes */
    private function flagChange(?User $actor, int $id, string $action, array $changes, ?callable $guard = null): void
    {
        DB::transaction(function () use ($actor, $id, $action, $changes, $guard): void {
            $r = DB::table('roadmaps')->where('id', $id)->lockForUpdate()->first() ?? throw new RoadmapInvalid('not_found');
            if ($guard !== null) {
                $guard($r);
            }
            DB::table('roadmaps')->where('id', $id)->update($changes + ['version' => $r->version + 1, 'updated_at' => now()]);
            Audit::log($actor, $action, 'roadmap', $id, array_intersect_key((array) $r, $changes), array_map(fn ($v) => $v instanceof \DateTimeInterface ? 'now' : $v, $changes));
        });
    }

    // ---- core ------------------------------------------------------------------------------------------------

    /**
     * @param  callable(object): void  $change
     * @return int the new version
     */
    private function mutate(User $actor, int $id, int $version, string $action, callable $change): int
    {
        $new = DB::transaction(function () use ($actor, $id, $version, $action, $change): int {
            $r = DB::table('roadmaps')->where('id', $id)->lockForUpdate()->first() ?? throw new RoadmapInvalid('not_found');
            RoadmapAccess::assertEdit($actor, $r);
            if ((int) $r->version !== $version) {
                throw new VersionConflict((int) $r->version);
            }
            $change($r);
            $new = $version + 1;
            DB::table('roadmaps')->where('id', $id)->update(['version' => $new, 'updated_by' => $actor->id, 'updated_at' => now()]);
            $this->indexer->reindex($id);
            if ($r->origin === 'community' && ! in_array($action, ['roadmap.publish', 'roadmap.unpublish'], true) && (bool) DB::table('roadmaps')->where('id', $id)->value('published')) {
                $this->assertModeration($actor, $id, false);   // edits to a live community roadmap are re-checked
            }
            Audit::log($actor, $action, 'roadmap', $id, ['version' => $version], ['version' => $new]);

            return $new;
        });
        Event::dispatch(new RoadmapChanged($id));   // after commit: the leaderboard recomputes this roadmap's points (idempotent)

        return $new;
    }
}
