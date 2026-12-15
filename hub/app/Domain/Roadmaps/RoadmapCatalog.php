<?php

namespace App\Domain\Roadmaps;

use App\Domain\Site\Seo;
use App\Social\Avatar;
use App\Social\Counters;
use App\Social\Name;
use App\Support\Cursor;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/**
 * Read side of the roadmaps: what visitors, the API and the editors see. One place decides visibility:
 * published, not hidden by moderation, and every category above it published. Nothing here touches private libraries.
 */
final class RoadmapCatalog
{
    public function __construct(private readonly SubtitleChoices $subtitles) {}

    // ---- visibility and categories ---------------------------------------------------------------------------

    /** Restricts a query on `roadmaps as r` to publicly visible roadmaps. */
    public function applyVisible(Builder $q): Builder
    {
        $ok = $this->visibleCategoryIds();

        return $q->where('r.published', true)->whereNull('r.hidden_at')
            ->where(fn (Builder $w) => $w->whereNull('r.category_id')->orWhereIn('r.category_id', $ok ?: [0]));
    }

    /** @return list<int> categories that are published together with all their ancestors */
    public function visibleCategoryIds(): array
    {
        $rows = DB::table('roadmap_categories')->get(['id', 'parent_id', 'published'])->keyBy('id');
        $ok = [];
        foreach ($rows as $row) {
            for ($c = $row, $guard = 0; $c !== null && $guard < 50; $c = $c->parent_id === null ? null : ($rows[$c->parent_id] ?? false), $guard++) {
                if ($c === false || ! $c->published) {
                    continue 2;
                }
            }
            $ok[] = (int) $row->id;
        }

        return $ok;
    }

    /** @return list<int> the category and everything below it */
    public function subtree(int $id): array
    {
        $children = DB::table('roadmap_categories')->get(['id', 'parent_id'])->groupBy('parent_id');
        $out = [$id];
        for ($i = 0; $i < count($out) && $i < 2000; $i++) {
            foreach ($children[$out[$i]] ?? [] as $c) {
                $out[] = (int) $c->id;
            }
        }

        return $out;
    }

    /**
     * Public category tree with roadmap counts per subtree.
     *
     * @return list<array<string, mixed>>
     */
    public function tree(string $lang, bool $publicOnly = true): array
    {
        $ok = $publicOnly ? array_flip($this->visibleCategoryIds()) : null;
        $cats = DB::table('roadmap_categories')->orderBy('sort_order')->orderBy('id')->get();
        $direct = $this->applyVisible(DB::table('roadmaps as r'))->whereNotNull('r.category_id')->groupBy('r.category_id')->selectRaw('r.category_id as cid, count(*) as n')->pluck('n', 'cid');
        $byParent = $cats->groupBy(fn (object $c): int => (int) ($c->parent_id ?? 0));
        $build = function (int $parent) use (&$build, $byParent, $ok, $direct, $lang): array {
            $out = [];
            foreach ($byParent[$parent] ?? [] as $c) {
                if ($ok !== null && ! isset($ok[$c->id])) {
                    continue;
                }
                $children = $build((int) $c->id);
                $count = (int) ($direct[$c->id] ?? 0) + array_sum(array_column($children, 'count'));
                $out[] = ['id' => (int) $c->id, 'parent_id' => $c->parent_id === null ? null : (int) $c->parent_id, 'slug' => $c->slug, 'name' => self::pick($c, 'name', $lang), 'name_fa' => $c->name_fa, 'name_en' => $c->name_en,
                    'description' => self::pick($c, 'description', $lang), 'description_fa' => $c->description_fa, 'description_en' => $c->description_en, 'icon' => $c->icon, 'published' => (bool) $c->published, 'version' => (int) $c->version, 'count' => $count, 'children' => $children];
            }

            return $out;
        };

        return $build(0);
    }

    /** @return list<array{slug: string, name: string}> from the root down to the category */
    public function breadcrumb(?int $categoryId, string $lang): array
    {
        $rows = DB::table('roadmap_categories')->get()->keyBy('id');
        $trail = [];
        for ($c = $rows[$categoryId] ?? null, $g = 0; $c !== null && $g < 50; $c = $c->parent_id === null ? null : ($rows[$c->parent_id] ?? null), $g++) {
            array_unshift($trail, ['slug' => $c->slug, 'name' => self::pick($c, 'name', $lang)]);
        }

        return $trail;
    }

    // ---- lists -----------------------------------------------------------------------------------------------

    /**
     * @param  array{tab?: string, origin?: string, category?: ?int, level?: ?string, offset?: int, limit?: int, author?: ?int}  $o
     * @return array{ids: list<int>, total: int}
     */
    public function listIds(array $o): array
    {
        $q = $this->applyVisible(DB::table('roadmaps as r'));
        $this->filters($q, $o);
        $tab = $o['tab'] ?? 'popular';
        if ($tab === 'featured') {
            $q->where('r.featured', true);
        }
        $total = (clone $q)->count();
        match ($tab) {
            'new' => $q->orderByDesc('r.published_at')->orderByDesc('r.id'),
            'featured' => $q->orderBy('r.sort_order')->orderByDesc('r.id'),
            'all' => $q->orderByDesc('r.featured')->orderBy('r.sort_order')->orderByDesc('r.id'),
            default => $q->orderByRaw("(r.learners_count + case when r.origin = 'official' then 3 else 0 end) desc")->orderByDesc('r.id'),
        };
        $ids = $q->offset(max(0, (int) ($o['offset'] ?? 0)))->limit(min(50, max(1, (int) ($o['limit'] ?? config('roadmaps.page_size')))))->pluck('r.id')->map(fn ($i) => (int) $i)->all();

        return ['ids' => $ids, 'total' => $total];
    }

    /** @param  array<string, mixed>  $o */
    public function filters(Builder $q, array $o): void
    {
        if (in_array($o['origin'] ?? 'all', ['official', 'community'], true)) {
            $q->where('r.origin', $o['origin']);
        }
        if (! empty($o['category'])) {
            $q->whereIn('r.category_id', $this->subtree((int) $o['category']));
        }
        if (in_array($o['level'] ?? null, config('roadmaps.levels'), true)) {
            $q->where('r.level', $o['level']);
        }
        if (! empty($o['author'])) {
            $q->where('r.created_by', (int) $o['author']);
        }
    }

    // ---- cards -----------------------------------------------------------------------------------------------

    /**
     * Card data for roadmaps, in the order of $ids. Includes unpublished ones (callers decide who may see them).
     *
     * @param  list<int>  $ids
     * @return list<array<string, mixed>>
     */
    public function cards(array $ids, string $lang): array
    {
        if ($ids === []) {
            return [];
        }
        $rows = DB::table('roadmaps')->whereIn('id', $ids)->get()->keyBy('id');
        $cats = DB::table('roadmap_categories')->whereIn('id', $rows->pluck('category_id')->filter()->unique())->get()->keyBy('id');
        $users = DB::table('users')->whereIn('id', $rows->pluck('created_by')->filter()->unique())->get(['id', 'name', 'username', 'avatar_version'])->keyBy('id');
        $counts = Counters::many('roadmap', array_map('intval', $ids));   // one query for the whole page
        $agg = DB::table('roadmap_steps')->whereIn('roadmap_id', $ids)->groupBy('roadmap_id')->selectRaw('roadmap_id, count(*) as n, coalesce(sum(duration_s), 0) as secs')->get()->keyBy('roadmap_id');
        $first = DB::table('roadmap_steps as s')->join('roadmap_sections as c', 'c.id', '=', 's.section_id')->whereIn('s.roadmap_id', $ids)
            ->orderBy('c.sort_order')->orderBy('c.id')->orderBy('s.sort_order')->orderBy('s.id')->get(['s.roadmap_id', 's.youtube_id'])->unique('roadmap_id')->keyBy('roadmap_id');

        $out = [];
        foreach ($ids as $id) {
            $r = $rows[$id] ?? null;
            if ($r === null) {
                continue;
            }
            $cat = $cats[$r->category_id] ?? null;
            $author = $users[$r->created_by] ?? null;
            $official = $r->origin === 'official';
            $cover = $r->cover_url ?: (isset($first[$id]) ? YoutubeMeta::thumbnail($first[$id]->youtube_id) : null);
            $out[] = [
                'id' => (int) $r->id, 'slug' => $r->slug, 'title' => self::pick($r, 'title', $lang), 'title_fa' => $r->title_fa, 'title_en' => $r->title_en,
                'summary' => self::pick($r, 'summary', $lang), 'level' => $r->level, 'hours' => $this->hours($r, (int) ($agg[$id]->secs ?? 0)),
                'cover' => $cover, 'tags' => json_decode((string) $r->tags, true) ?: [], 'featured' => (bool) $r->featured, 'published' => (bool) $r->published, 'hidden' => $r->hidden_at !== null,
                'origin' => $r->origin, 'promoted' => $r->promoted_at !== null,
                // Official roadmaps show the Pisheyar mark; community (and promoted ones, which keep their author's credit) show the author.
                'author' => $author !== null && (! $official || $r->promoted_at !== null) ? ['id' => (int) $author->id, 'name' => Name::of($author), 'username' => $author->username, 'avatar_url' => Avatar::url((int) $author->id, (int) $author->avatar_version), 'initial' => mb_strtoupper(mb_substr(Name::of($author), 0, 1))] : null,
                'category' => $cat === null ? null : ['id' => (int) $cat->id, 'slug' => $cat->slug, 'name' => self::pick($cat, 'name', $lang)],
                'learners' => (int) $r->learners_count, 'steps' => (int) ($agg[$id]->n ?? 0), 'duration_s' => (int) ($agg[$id]->secs ?? 0), 'version' => (int) $r->version,
                'published_at' => $r->published_at, 'created_by' => $r->created_by === null ? null : (int) $r->created_by,
                'social' => ['type' => 'roadmap', 'id' => (int) $r->id, 'counts' => $counts[(int) $r->id], 'url' => '/learn/'.$r->slug],
            ];
        }

        return $out;
    }

    private function hours(object $r, int $secs): ?float
    {
        if ($r->estimated_hours !== null) {
            return (float) $r->estimated_hours;
        }

        return $secs > 0 ? round($secs / 3600, 1) : null;
    }

    // ---- detail ----------------------------------------------------------------------------------------------

    /**
     * Full roadmap with sections, steps and resolved subtitles; null when it is not visible to the caller.
     *
     * @return array<string, mixed>|null
     */
    public function detail(string $slug, string $lang, bool $includeHidden = false, bool $flags = false): ?array
    {
        $row = DB::table('roadmaps')->where('slug', $slug)->first();
        if ($row === null) {
            return null;
        }
        if (! $includeHidden && ! $this->applyVisible(DB::table('roadmaps as r'))->where('r.id', $row->id)->exists()) {
            return null;
        }

        return $this->assemble($row, $lang, $flags);
    }

    /** @return array<string, mixed> */
    public function assemble(object $row, string $lang, bool $flags = false): array
    {
        $card = $this->cards([(int) $row->id], $lang)[0];
        $sections = DB::table('roadmap_sections')->where('roadmap_id', $row->id)->orderBy('sort_order')->orderBy('id')->get();
        $steps = DB::table('roadmap_steps')->where('roadmap_id', $row->id)->orderBy('sort_order')->orderBy('id')->get()->groupBy('section_id');
        $outSections = [];
        $attention = 0;
        foreach ($sections as $s) {
            $list = [];
            foreach ($steps[$s->id] ?? [] as $st) {
                $step = $this->presentStep($st, $lang);
                $attention += $step['needs_attention'] ? 1 : 0;
                $list[] = $step;
            }
            $outSections[] = ['id' => (int) $s->id, 'title' => self::pick($s, 'title', $lang), 'title_fa' => $s->title_fa, 'title_en' => $s->title_en, 'description' => self::pick($s, 'description', $lang),
                'description_fa' => $s->description_fa, 'description_en' => $s->description_en, 'steps' => $list];
        }
        $prereq = DB::table('roadmap_prerequisites')->where('roadmap_id', $row->id)->orderBy('sort_order')->pluck('requires_id')->map(fn ($i) => (int) $i)->all();
        $visiblePrereq = $this->applyVisible(DB::table('roadmaps as r'))->whereIn('r.id', $prereq ?: [0])->pluck('r.id')->map(fn ($i) => (int) $i)->all();

        return $card + [
            'description' => self::pick($row, 'description', $lang), 'description_html' => Markdown::render(self::pick($row, 'description', $lang)),
            'row' => $row, 'category_trail' => $this->breadcrumb($row->category_id === null ? null : (int) $row->category_id, $lang), 'sections' => $outSections,
            'prerequisites' => $this->cards(array_values(array_filter($prereq, fn ($i) => in_array($i, $visiblePrereq, true))), $lang), 'prerequisite_ids' => $prereq, 'attention' => $attention,
            'suggested_category' => $row->suggested_category, 'hidden_reason' => $row->hidden_reason,
        ];
    }

    /** @return array<string, mixed> */
    public function presentStep(object $st, string $lang, ?string $stepLang = null): array
    {
        $subs = [];
        $attention = false;
        foreach (SubtitleChoices::LANGS as $l) {
            $chosen = $st->{'rev_'.$l.'_id'} === null ? null : (int) $st->{'rev_'.$l.'_id'};
            $res = $this->subtitles->resolve($st->video_id === null ? null : (int) $st->video_id, $chosen, $l);
            $subs[$l] = $res;
            // flagged for the admin: a pick exists but could not be served as chosen
            $attention = $attention || ($chosen !== null && ($res === null || $res['fallback']));
        }
        $links = [];
        foreach (json_decode((string) $st->links, true) ?: [] as $l) {
            if (is_array($l) && ($u = Markdown::safeUrl((string) ($l['url'] ?? ''))) !== null) {
                $links[] = ['label' => mb_substr((string) ($l['label'] ?? $u), 0, 80), 'url' => $u];
            }
        }
        $title = self::pick($st, 'title', $lang) ?: (string) $st->yt_title;

        return [
            'id' => (int) $st->id, 'section_id' => (int) $st->section_id, 'youtube_id' => $st->youtube_id, 'title' => $title ?: $st->youtube_id, 'title_fa' => $st->title_fa, 'title_en' => $st->title_en, 'yt_title' => $st->yt_title, 'channel' => $st->yt_channel,
            'duration_s' => $st->duration_s === null ? null : (int) $st->duration_s, 'thumbnail' => YoutubeMeta::thumbnail($st->youtube_id), 'video_id' => $st->video_id === null ? null : (int) $st->video_id,
            'notes' => self::pick($st, 'notes', $lang), 'notes_html' => Markdown::render(self::pick($st, 'notes', $lang)), 'practice' => self::pick($st, 'practice', $lang), 'practice_html' => Markdown::render(self::pick($st, 'practice', $lang)),
            'notes_fa' => $st->notes_fa, 'notes_en' => $st->notes_en, 'practice_fa' => $st->practice_fa, 'practice_en' => $st->practice_en,
            'links' => $links, 'subtitles' => $subs, 'rev_en_id' => $st->rev_en_id, 'rev_fa_id' => $st->rev_fa_id, 'needs_attention' => $attention,
        ];
    }

    // ---- sitemap ---------------------------------------------------------------------------------------------

    /** @return list<array{path: string, lastmod: string}> language-neutral paths of public learn pages */
    public function sitemapPaths(): array
    {
        $out = [['path' => '/learn', 'lastmod' => now()->toDateString()]];
        foreach ($this->flatten($this->tree('en')) as $c) {
            if ($c['count'] > 0) {
                $out[] = ['path' => '/learn/c/'.$c['slug'], 'lastmod' => now()->toDateString()];
            }
        }
        foreach ($this->applyVisible(DB::table('roadmaps as r'))->orderBy('r.id')->get(['r.slug', 'r.updated_at']) as $r) {
            $out[] = ['path' => '/learn/'.$r->slug, 'lastmod' => substr((string) $r->updated_at, 0, 10) ?: now()->toDateString()];
        }

        return $out;
    }

    /** @param  list<array<string, mixed>>  $tree @return list<array<string, mixed>> */
    private function flatten(array $tree): array
    {
        $out = [];
        foreach ($tree as $c) {
            $out[] = $c;
            $out = array_merge($out, $this->flatten($c['children']));
        }

        return $out;
    }

    /** Language-neutral path -> absolute URL helper kept here so sitemap and pages agree. */
    public static function url(string $lang, string $path): string
    {
        return Seo::url($lang, $path);
    }

    /** The value of `{field}_{lang}` with the other language as a fallback when empty. */
    public static function pick(object $row, string $field, string $lang): string
    {
        $a = (string) ($row->{$field.'_'.$lang} ?? '');

        return $a !== '' ? $a : (string) ($row->{$field.'_'.($lang === 'fa' ? 'en' : 'fa')} ?? '');
    }

    /** Opaque cursor helper for the API (offset based; the lists are small and curated). */
    public static function cursorOffset(?string $cursor): int
    {
        return (int) (Cursor::decode($cursor)[0] ?? 0);
    }
}
