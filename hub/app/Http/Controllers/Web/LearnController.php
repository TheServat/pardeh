<?php

namespace App\Http\Controllers\Web;

use App\Domain\Content\CueFormat;
use App\Domain\Content\RevisionReader;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Domain\Roadmaps\RoadmapSearch;
use App\Domain\Roadmaps\SubtitleChoices;
use App\Domain\Site\Cms;
use App\Domain\Site\Seo;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use App\Models\Revision;
use App\Social\Comments;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\DB;
use Illuminate\View\View;

/** Public learning-roadmap pages: anonymous and cacheable (personal bits are filled in by learn.js from /learn/me/*). */
class LearnController extends Controller
{
    public function __construct(private readonly RoadmapCatalog $catalog, private readonly RoadmapSearch $search, private readonly SubtitleChoices $subtitles) {}

    public function index(Request $request, string $lang = 'fa'): View
    {
        $o = $this->options($request);
        $q = trim((string) $request->query('q', ''));
        $page = max(1, min(200, (int) $request->query('page', 1)));
        $size = (int) config('roadmaps.page_size');
        $o['offset'] = ($page - 1) * $size;
        $o['limit'] = $size;
        $extra = [];
        if ($q !== '') {
            $res = $this->search->search($q, $o);
            $cards = $this->catalog->cards($res['ids'], $lang);
            $total = $res['total'];
            $extra = ['q' => $q, 'suggestion' => $res['suggestion']];
            if ($total < 3) {
                // few results: show related roadmaps (similar to the best hit, else popular) with priority below the hits
                $seed = $res['ids'][0] ?? null;
                $rel = $seed !== null ? $this->search->similar($seed, 6) : $this->catalog->listIds(['tab' => 'popular', 'limit' => 6])['ids'];
                $extra['related'] = $this->catalog->cards(array_values(array_diff($rel, $res['ids'])), $lang);
            }
        } else {
            $list = $this->catalog->listIds($o);
            $cards = $this->catalog->cards($list['ids'], $lang);
            $total = $list['total'];
        }

        return $this->page($lang, 'learn.index', '/learn', $request, [
            'cards' => $cards, 'total' => $total, 'page' => $page, 'pages' => (int) ceil($total / $size), 'o' => $o, 'tree' => $this->catalog->tree($lang), 'category' => null,
        ] + $extra, ['title' => Seo::title(trans('learn.seo_title', [], $lang)), 'description' => trans('learn.seo_desc', [], $lang), 'noindex' => $q !== '' || $page > 1 || $request->query->count() > 0,
            'jsonld' => $q === '' ? [$this->itemList($cards, $lang)] : []]);
    }

    public function category(Request $request, string $category, string $lang = 'fa'): View
    {
        $row = DB::table('roadmap_categories')->where('slug', $category)->first();
        abort_if($row === null || ! in_array((int) $row->id, $this->catalog->visibleCategoryIds(), true), 404);
        $o = $this->options($request) + ['category' => (int) $row->id];
        $o['category'] = (int) $row->id;
        $page = max(1, min(200, (int) $request->query('page', 1)));
        $size = (int) config('roadmaps.page_size');
        $list = $this->catalog->listIds($o + ['offset' => ($page - 1) * $size, 'limit' => $size]);
        $cards = $this->catalog->cards($list['ids'], $lang);
        $name = RoadmapCatalog::pick($row, 'name', $lang);
        $trail = $this->catalog->breadcrumb((int) $row->id, $lang);
        $crumbs = [[(string) Settings::get('site.name'), Seo::url($lang, '/')], [trans('learn.title', [], $lang), Seo::url($lang, '/learn')]];
        foreach ($trail as $t) {
            $crumbs[] = [$t['name'], Seo::url($lang, '/learn/c/'.$t['slug'])];
        }

        return $this->page($lang, 'learn.index', '/learn/c/'.$row->slug, $request, [
            'cards' => $cards, 'total' => $list['total'], 'page' => $page, 'pages' => (int) ceil($list['total'] / $size), 'o' => $o, 'tree' => $this->catalog->tree($lang),
            'category' => ['row' => $row, 'name' => $name, 'description' => RoadmapCatalog::pick($row, 'description', $lang), 'trail' => $trail],
        ], ['title' => Seo::title(trans('learn.seo_category', ['name' => $name], $lang)), 'description' => Seo::description(RoadmapCatalog::pick($row, 'description', $lang) ?: trans('learn.seo_category_desc', ['name' => $name], $lang)), 'noindex' => $page > 1 || $request->query->count() > 0,
            'jsonld' => [Seo::breadcrumbs($crumbs), $this->itemList($cards, $lang)]]);
    }

    public function roadmap(Request $request, string $slug, string $lang = 'fa'): View
    {
        $r = $this->catalog->detail($slug, $lang);
        abort_if($r === null, 404);

        return $this->roadmapView($request, $lang, $r, false);
    }

    /** Shared by the public page and the editors' preview (which may show drafts). @param  array<string, mixed>  $r */
    public function roadmapView(Request $request, string $lang, array $r, bool $preview): View
    {
        $similar = $preview ? [] : $this->catalog->cards($this->search->similar((int) $r['id'], 6), $lang);
        $crumbs = [[(string) Settings::get('site.name'), Seo::url($lang, '/')], [trans('learn.title', [], $lang), Seo::url($lang, '/learn')]];
        foreach ($r['category_trail'] as $t) {
            $crumbs[] = [$t['name'], Seo::url($lang, '/learn/c/'.$t['slug'])];
        }
        $crumbs[] = [$r['title'], Seo::url($lang, '/learn/'.$r['slug'])];

        return $this->page($lang, 'learn.roadmap', '/learn/'.$r['slug'], $request, ['r' => $r, 'similar' => $similar, 'preview' => $preview, 'comments' => $preview ? null : (new Comments)->page('roadmap', (int) $r['id'], max(1, (int) $request->query('cpage', 1)))],
            ['title' => Seo::title($r['title'], trans('learn.seo_roadmap', [], $lang)), 'description' => Seo::description($r['summary'] ?: strip_tags($r['description_html'])) ?: trans('learn.seo_desc', [], $lang), 'noindex' => $preview,
                'image' => $r['cover'], 'jsonld' => [Seo::breadcrumbs($crumbs), $this->courseLd($r, $lang)]]);
    }

    public function lesson(Request $request, string $slug, int $step, string $lang = 'fa'): View
    {
        $r = $this->catalog->detail($slug, $lang);
        abort_if($r === null, 404);
        $flat = [];
        foreach ($r['sections'] as $s) {
            foreach ($s['steps'] as $st) {
                $flat[] = $st + ['section_title' => $s['title']];
            }
        }
        $i = array_search($step, array_column($flat, 'id'), true);
        abort_if($i === false, 404);

        return $this->page($lang, 'learn.lesson', '/learn/'.$slug.'/lesson/'.$step, $request, ['r' => $r, 'comments' => (new Comments)->page('roadmap', (int) $r['id'], max(1, (int) $request->query('cpage', 1))), 'step' => $flat[$i], 'index' => $i, 'total' => count($flat), 'prev' => $flat[$i - 1] ?? null, 'next' => $flat[$i + 1] ?? null],
            ['title' => Seo::title($flat[$i]['title'], $r['title']), 'description' => Seo::description(strip_tags($flat[$i]['notes_html']) ?: $r['summary']) ?: trans('learn.seo_desc', [], $lang), 'image' => $flat[$i]['thumbnail'],
                'jsonld' => [$this->videoLd($flat[$i], $lang)]]);
    }

    /** Subtitle file of a lesson (the chosen revision, or the fallback), as .vtt or .srt. */
    public function subtitle(string $slug, int $step, string $track, string $ext): Response
    {
        abort_unless(in_array($ext, ['vtt', 'srt'], true) && in_array($track, SubtitleChoices::LANGS, true), 404);
        $r = $this->catalog->detail($slug, 'en');
        abort_if($r === null, 404);
        $st = DB::table('roadmap_steps')->where('id', $step)->where('roadmap_id', $r['id'])->first();
        abort_if($st === null, 404);
        $res = $this->subtitles->resolve($st->video_id === null ? null : (int) $st->video_id, $st->{'rev_'.$track.'_id'} === null ? null : (int) $st->{'rev_'.$track.'_id'}, $track);
        abort_if($res === null, 404);
        $revision = Revision::query()->findOrFail($res['revision_id']);
        $reader = app(RevisionReader::class);
        $body = $ext === 'vtt' ? $reader->fullText($revision) : $this->srt($reader->cues($revision));

        return response($body, 200, ['Content-Type' => ($ext === 'vtt' ? 'text/vtt' : 'application/x-subrip').'; charset=utf-8',
            'Content-Disposition' => 'attachment; filename="'.$st->youtube_id.'.'.$track.'.'.$ext.'"', 'X-Content-Type-Options' => 'nosniff']);
    }

    public function suggest(Request $request, string $lang = 'fa'): JsonResponse
    {
        return response()->json($this->search->suggest((string) $request->query('q', ''), $lang));
    }

    // ---- helpers ---------------------------------------------------------------------------------------------

    /** @param  list<array{0: int, 1: int, 2: string}>  $cues */
    private function srt(array $cues): string
    {
        $t = fn (int $ms) => str_replace('.', ',', CueFormat::time($ms));
        $out = '';
        foreach ($cues as $i => [$a, $b, $text]) {
            $out .= ($i + 1)."\n".$t($a).' --> '.$t($b)."\n".$text."\n\n";
        }

        return $out;
    }

    /** @return array{tab: string, origin: string, level: ?string} */
    private function options(Request $request): array
    {
        $tab = (string) $request->query('tab', 'popular');
        $origin = (string) $request->query('origin', 'all');
        $level = (string) $request->query('level', '');

        return ['tab' => in_array($tab, ['popular', 'new', 'featured', 'all'], true) ? $tab : 'popular', 'origin' => in_array($origin, ['official', 'community'], true) ? $origin : 'all',
            'level' => in_array($level, config('roadmaps.levels'), true) ? $level : null];
    }

    /**
     * @param  array<string, mixed>  $data
     * @param  array<string, mixed>  $meta
     */
    private function page(string $lang, string $view, string $path, Request $request, array $data, array $meta): View
    {
        app()->setLocale($lang);
        $s = Cms::published($lang);
        $meta += ['path' => $path, 'jsonld' => []];

        return view($view, $data + ['lang' => $lang, 'p' => $lang === 'en' ? '/en' : '', 's' => $s, 'meta' => $meta, 'repo' => (string) Settings::get('site.repo_url'), 'release' => null]);
    }

    /**
     * @param  list<array<string, mixed>>  $cards
     * @return array<string, mixed>
     */
    private function itemList(array $cards, string $lang): array
    {
        return ['@context' => 'https://schema.org', '@type' => 'ItemList', 'itemListElement' => array_map(fn ($c, $i) => ['@type' => 'ListItem', 'position' => $i + 1, 'url' => Seo::url($lang, '/learn/'.$c['slug']), 'name' => $c['title']], $cards, array_keys($cards))];
    }

    /**
     * @param  array<string, mixed>  $r
     * @return array<string, mixed>
     */
    private function courseLd(array $r, string $lang): array
    {
        $items = [];
        $n = 0;
        foreach ($r['sections'] as $s) {
            foreach ($s['steps'] as $st) {
                $items[] = ['@type' => 'ListItem', 'position' => ++$n, 'url' => Seo::url($lang, '/learn/'.$r['slug'].'/lesson/'.$st['id']), 'name' => $st['title']];
            }
        }
        $provider = $r['origin'] === 'official' ? ['@type' => 'Organization', 'name' => (string) Settings::get('site.org_name'), 'url' => Seo::base()] : ['@type' => 'Person', 'name' => $r['author']['name'] ?? 'Pisheyar'];

        return array_filter(['@context' => 'https://schema.org', '@type' => 'Course', 'name' => $r['title'], 'description' => $r['summary'] ?: strip_tags($r['description_html']), 'url' => Seo::url($lang, '/learn/'.$r['slug']), 'inLanguage' => $lang,
            'educationalLevel' => $r['level'], 'provider' => $provider, 'image' => $r['cover'], 'timeRequired' => $r['duration_s'] ? 'PT'.max(1, (int) round($r['duration_s'] / 60)).'M' : null,
            'hasPart' => ['@type' => 'ItemList', 'numberOfItems' => $n, 'itemListElement' => $items]], fn ($v) => $v !== null);
    }

    /**
     * @param  array<string, mixed>  $st
     * @return array<string, mixed>
     */
    private function videoLd(array $st, string $lang): array
    {
        return array_filter(['@context' => 'https://schema.org', '@type' => 'VideoObject', 'name' => $st['title'], 'description' => mb_substr(strip_tags($st['notes_html']), 0, 300) ?: $st['title'], 'thumbnailUrl' => $st['thumbnail'],
            'embedUrl' => 'https://www.youtube-nocookie.com/embed/'.$st['youtube_id'], 'duration' => $st['duration_s'] ? 'PT'.intdiv($st['duration_s'], 60).'M'.($st['duration_s'] % 60).'S' : null], fn ($v) => $v !== null);
    }
}
