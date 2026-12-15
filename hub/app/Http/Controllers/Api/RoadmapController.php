<?php

namespace App\Http\Controllers\Api;

use App\Domain\Roadmaps\Progress;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Domain\Roadmaps\RoadmapSearch;
use App\Domain\Site\Seo;
use App\Http\Controllers\Controller;
use App\Support\Cursor;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

/** Public roadmap API v1 for the mobile and desktop apps (documented in openapi.yaml). Only publicly visible content. */
class RoadmapController extends Controller
{
    public function __construct(private readonly RoadmapCatalog $catalog, private readonly RoadmapSearch $search) {}

    public function categories(Request $request): JsonResponse
    {
        $lang = $this->lang($request);
        $strip = function (array $nodes) use (&$strip): array {
            return array_map(fn ($n) => ['id' => $n['id'], 'slug' => $n['slug'], 'name' => ['fa' => $n['name_fa'], 'en' => $n['name_en']], 'description' => $n['description'], 'icon' => $n['icon'], 'count' => $n['count'], 'children' => $strip($n['children'])], $nodes);
        };

        return response()->json(['categories' => $strip($this->catalog->tree($lang))]);
    }

    public function index(Request $request): JsonResponse
    {
        $o = $this->filters($request);
        $offset = RoadmapCatalog::cursorOffset($request->query('cursor'));
        $limit = (int) min(50, max(1, (int) $request->query('limit', 20)));
        $q = trim((string) $request->query('q', ''));
        if ($q !== '') {
            $res = $this->search->search($q, $o + ['offset' => $offset, 'limit' => $limit]);
            $ids = $res['ids'];
            $total = $res['total'];
            $extra = ['suggestion' => $res['suggestion'], 'related' => $total < 3 ? $this->cards($this->search->similar($ids[0] ?? 0, 6) ?: $this->catalog->listIds(['tab' => 'popular', 'limit' => 6])['ids'], $request) : []];
        } else {
            $res = $this->catalog->listIds($o + ['offset' => $offset, 'limit' => $limit, 'tab' => (string) $request->query('tab', 'popular')]);
            $ids = $res['ids'];
            $total = $res['total'];
            $extra = [];
        }

        return response()->json(['items' => $this->cards($ids, $request), 'total' => $total, 'next_cursor' => $offset + $limit < $total ? Cursor::encode([$offset + $limit]) : null] + $extra);
    }

    public function suggest(Request $request): JsonResponse
    {
        return response()->json($this->search->suggest((string) $request->query('q', ''), $this->lang($request)));
    }

    public function show(Request $request, string $slug): JsonResponse
    {
        $lang = $this->lang($request);
        $r = $this->catalog->detail($slug, $lang);
        abort_if($r === null, 404);
        $sections = array_map(fn ($s) => ['id' => $s['id'], 'title' => ['fa' => $s['title_fa'], 'en' => $s['title_en']], 'description' => $s['description'], 'lessons' => array_map(fn ($st) => [
            'id' => $st['id'], 'youtube_id' => $st['youtube_id'], 'title' => $st['title'], 'duration_s' => $st['duration_s'], 'thumbnail' => $st['thumbnail'], 'notes' => $st['notes'], 'practice' => $st['practice'], 'links' => $st['links'],
            // chosen (or fallback) subtitle per language; fetch content with GET /v1/tracks/{track_id}/content?revision={revision_id}
            'subtitles' => array_map(fn ($sub) => $sub === null ? null : ['track_id' => $sub['track_id'], 'revision_id' => $sub['revision_id']], $st['subtitles']),
        ], $s['steps'])], $r['sections']);

        return response()->json($this->card($this->catalog->cards([$r['id']], $lang)[0]) + [
            'description' => $r['description'], 'category_trail' => $r['category_trail'], 'sections' => $sections,
            'prerequisites' => array_map(fn ($c) => $this->card($c), $r['prerequisites']), 'similar' => $this->cards($this->search->similar($r['id'], 6), $request),
        ]);
    }

    /** Progress for roadmaps (?ids=1,2) and, with ?roadmap=ID, the finished step ids. */
    public function progress(Request $request, Progress $progress): JsonResponse
    {
        $ids = array_slice(array_values(array_unique(array_filter(array_map('intval', explode(',', (string) $request->query('ids', ''))), fn ($i) => $i > 0))), 0, 60);
        $out = ['progress' => (object) $progress->summary($request->user()->id, $ids)];
        if (($rid = (int) $request->query('roadmap', 0)) > 0) {
            $out['done_step_ids'] = $progress->forRoadmap($request->user()->id, $rid)['done'];
        }

        return response()->json($out);
    }

    /** Idempotent PUT; `ts` (ms) orders offline writes, an older one than the stored one is ignored. */
    public function mark(Request $request, int $step, Progress $progress): JsonResponse
    {
        $d = $request->validate(['done' => ['required', 'boolean'], 'ts' => ['nullable', 'integer', 'min:0']]);
        abort_unless($progress->set($request->user()->id, $step, (bool) $d['done'], isset($d['ts']) ? (int) $d['ts'] : null, $this->catalog), 404);
        $rid = (int) DB::table('roadmap_steps')->where('id', $step)->value('roadmap_id');

        return response()->json(['step_id' => $step, 'step_done' => (bool) $d['done']] + $progress->summary($request->user()->id, [$rid])[$rid]);
    }

    // ---- shaping ---------------------------------------------------------------------------------------------

    private function lang(Request $request): string
    {
        return $request->query('lang') === 'en' ? 'en' : 'fa';
    }

    /** @return array{tab?: string, origin: string, level: ?string, category: ?int} */
    private function filters(Request $request): array
    {
        $cat = (string) $request->query('category', '');

        return ['origin' => in_array($request->query('origin'), ['official', 'community'], true) ? (string) $request->query('origin') : 'all',
            'level' => in_array($request->query('level'), config('roadmaps.levels'), true) ? (string) $request->query('level') : null,
            'category' => $cat === '' ? null : (int) (DB::table('roadmap_categories')->where('slug', $cat)->value('id') ?? -1)];
    }

    /**
     * @param  list<int>  $ids
     * @return list<array<string, mixed>>
     */
    private function cards(array $ids, Request $request): array
    {
        return array_map(fn ($c) => $this->card($c), $this->catalog->cards($ids, $this->lang($request)));
    }

    /**
     * @param  array<string, mixed>  $c
     * @return array<string, mixed>
     */
    private function card(array $c): array
    {
        return [
            'id' => $c['id'], 'slug' => $c['slug'], 'url' => Seo::url('fa', '/learn/'.$c['slug']), 'title' => ['fa' => $c['title_fa'], 'en' => $c['title_en']], 'summary' => $c['summary'], 'level' => $c['level'], 'hours' => $c['hours'],
            'cover' => $c['cover'], 'tags' => $c['tags'], 'featured' => $c['featured'],
            // origin is always present: clients show the Pisheyar badge for "official" and the author for "community" (promoted ones keep their author)
            'origin' => $c['origin'], 'author' => $c['author'] === null ? null : ['id' => $c['author']['id'], 'name' => $c['author']['name'], 'username' => $c['author']['username'], 'avatar_url' => url($c['author']['avatar_url'])],
            'counts' => ['likes' => $c['social']['counts']['likes'], 'saves' => $c['social']['counts']['saves'], 'comments' => $c['social']['counts']['comments']],
            'category' => $c['category'], 'learners' => $c['learners'], 'steps_count' => $c['steps'], 'duration_s' => $c['duration_s'], 'published_at' => $c['published_at'],
        ];
    }
}
