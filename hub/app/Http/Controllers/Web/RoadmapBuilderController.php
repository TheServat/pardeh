<?php

namespace App\Http\Controllers\Web;

use App\Domain\Roadmaps\RoadmapAccess;
use App\Domain\Roadmaps\RoadmapBuilder;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Domain\Roadmaps\RoadmapForbidden;
use App\Domain\Roadmaps\RoadmapInvalid;
use App\Domain\Roadmaps\SubtitleChoices;
use App\Domain\Roadmaps\VersionConflict;
use App\Domain\Roadmaps\YoutubeMeta;
use App\Http\Controllers\Controller;
use App\Support\Problem;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\View\View;

/**
 * One builder for both audiences. The route default `scope` is `admin` (/admin/roadmaps, official roadmaps, every roadmap
 * visible to staff) or `user` (/learn/my, own community roadmaps only). Authorization is enforced in the domain layer
 * (RoadmapAccess), not by the URL, so a user cannot reach someone else's roadmap or create an official one by changing scope.
 */
class RoadmapBuilderController extends Controller
{
    public function __construct(private readonly RoadmapBuilder $builder, private readonly RoadmapCatalog $catalog, private readonly SubtitleChoices $subtitles) {}

    private function admin(Request $request): bool
    {
        return $request->route('scope') === 'admin';
    }

    private function base(Request $request): string
    {
        return $this->admin($request) ? '/admin/roadmaps' : '/learn/my';
    }

    private function lang(): string
    {
        return app()->getLocale() === 'en' ? 'en' : 'fa';
    }

    public function index(Request $request): View
    {
        $user = $request->user();
        $q = DB::table('roadmaps as r')->orderByDesc('r.updated_at');
        if ($this->admin($request)) {
            abort_unless(RoadmapAccess::canModerate($user), 403);
            foreach (['origin' => ['official', 'community'], 'state' => ['draft', 'published', 'hidden']] as $f => $allowed) {
                $v = (string) $request->query($f, '');
                if (in_array($v, $allowed, true)) {
                    match ($v) {
                        'draft' => $q->where('r.published', false), 'published' => $q->where('r.published', true)->whereNull('r.hidden_at'), 'hidden' => $q->whereNotNull('r.hidden_at'),
                        default => $q->where('r.origin', $v),
                    };
                }
            }
            if (($term = trim((string) $request->query('q', ''))) !== '') {
                $q->where(fn ($w) => $w->where('r.title_en', 'like', '%'.$term.'%')->orWhere('r.title_fa', 'like', '%'.$term.'%'));
            }
        } else {
            $q->where('r.created_by', $user->id)->where('r.origin', 'community');
        }
        $rows = $q->paginate(30)->withQueryString();
        $cards = collect($this->catalog->cards($rows->pluck('id')->map(fn ($i) => (int) $i)->all(), $this->lang()))->keyBy('id');

        return view('builder.index', ['rows' => $rows, 'cards' => $cards, 'base' => $this->base($request), 'admin' => $this->admin($request), 'canEditAll' => $user->isAdmin()]);
    }

    public function create(Request $request): View
    {
        abort_if($this->admin($request) && ! $request->user()->isAdmin(), 403);

        return view('builder.new', ['base' => $this->base($request), 'admin' => $this->admin($request), 'categories' => $this->catalog->tree($this->lang(), $this->admin($request) ? false : true)]);
    }

    public function store(Request $request): RedirectResponse
    {
        abort_if($this->admin($request) && ! $request->user()->isAdmin(), 403);
        $d = $this->validated($request, true);
        try {
            $id = $this->builder->create($request->user(), $d, $this->admin($request));
        } catch (RoadmapInvalid|RoadmapForbidden $e) {
            return back()->withInput()->withErrors(['roadmap' => $this->message($e)]);
        }

        return redirect($this->base($request).'/'.$id)->with('status', 'saved');
    }

    public function edit(Request $request, int $id): View
    {
        $row = DB::table('roadmaps')->where('id', $id)->first();
        abort_if($row === null, 404);
        $user = $request->user();
        // Editors see their roadmap; moderators may look at any one in the admin area (read-only there).
        abort_unless(RoadmapAccess::canEdit($user, $row) || ($this->admin($request) && RoadmapAccess::canModerate($user)), 404);
        $r = $this->catalog->assemble($row, $this->lang(), true);

        return view('builder.edit', [
            'r' => $r, 'base' => $this->base($request), 'admin' => $this->admin($request), 'canEdit' => RoadmapAccess::canEdit($user, $row), 'canModerate' => RoadmapAccess::canModerate($user), 'isAdmin' => $user->isAdmin(),
            'categories' => $this->catalog->tree($this->lang(), false), 'others' => DB::table('roadmaps')->where('id', '<>', $id)->orderBy('title_en')->limit(500)->get(['id', 'title_fa', 'title_en', 'origin']),
            'levels' => config('roadmaps.levels'), 'tagsText' => implode(', ', $r['tags']),
        ]);
    }

    /** Preview exactly as visitors would see it (drafts included, never indexed). */
    public function preview(Request $request, int $id): View
    {
        $row = DB::table('roadmaps')->where('id', $id)->first();
        abort_if($row === null || ! (RoadmapAccess::canEdit($request->user(), $row) || RoadmapAccess::canModerate($request->user())), 404);
        $lang = $request->query('lang') === 'en' ? 'en' : 'fa';

        return app(LearnController::class)->roadmapView($request, $lang, $this->catalog->assemble($row, $lang), true);
    }

    /** Mutating actions. Everything but a few moderator actions needs the roadmap version the editor was looking at. */
    public function act(Request $request, int $id, string $action, ?string $target = null): RedirectResponse|JsonResponse
    {
        $user = $request->user();
        $json = $request->expectsJson();
        $target = $target === null ? null : (int) $target;
        try {
            $version = (int) $request->input('v', 0);
            $result = match ($action) {
                'save' => $this->builder->update($user, $id, $version, $this->validated($request, false)),
                'publish' => $this->builder->publish($user, $id, $version),
                'unpublish' => $this->builder->unpublish($user, $id, $version),
                'section-add' => $this->builder->addSection($user, $id, $version, $request->validate($this->sectionRules())),
                'section-update' => $this->builder->updateSection($user, $id, $version, (int) $target, $request->validate($this->sectionRules())),
                'section-delete' => $this->builder->deleteSection($user, $id, $version, (int) $target),
                'step-add' => $this->builder->addStep($user, $id, $version, (int) $target, (string) $request->validate(['link' => ['required', 'string', 'max:300']])['link']),
                'step-update' => $this->builder->updateStep($user, $id, $version, (int) $target, $this->stepData($request)),
                'step-delete' => $this->builder->deleteStep($user, $id, $version, (int) $target),
                'reorder-sections' => $this->builder->reorderSections($user, $id, $version, array_map('intval', (array) $request->input('ids', []))),
                'reorder-steps' => $this->builder->reorderSteps($user, $id, $version, array_map(fn ($ids) => array_map('intval', (array) $ids), (array) $request->input('map', []))),
                'delete' => $this->builder->delete($user, $id),
                'duplicate' => $this->builder->duplicate($user, $id),
                'feature' => $this->builder->setFeatured($user, $id, $request->boolean('on')),
                'hide' => $this->builder->setHidden($user, $id, true, (string) $request->input('reason', '')),
                'unhide' => $this->builder->setHidden($user, $id, false),
                'promote' => $this->builder->promote($user, $id),
                default => abort(404),
            };
        } catch (VersionConflict $e) {
            return $json ? Problem::make(409, 'Conflict', __('learn.error.conflict'), ['current_version' => $e->currentVersion]) : back()->withInput()->withErrors(['roadmap' => __('learn.error.conflict')]);
        } catch (RoadmapInvalid|RoadmapForbidden $e) {
            $status = $e instanceof RoadmapForbidden ? 403 : 422;

            return $json ? Problem::make($status, 'Rejected', $this->message($e)) : back()->withInput()->withErrors(['roadmap' => $this->message($e)]);
        }
        if ($json) {
            return response()->json(['ok' => true, 'version' => is_int($result) && ! in_array($action, ['duplicate'], true) ? $result : null]);
        }
        if ($action === 'delete') {
            return redirect($this->base($request))->with('status', 'saved');
        }
        if ($action === 'duplicate') {
            return redirect($this->base($request).'/'.$result)->with('status', 'saved');
        }

        return back()->with('status', 'saved');
    }

    /** YouTube link -> title/duration and the Hub's subtitle revisions for it (the picker). */
    public function lookup(Request $request): JsonResponse
    {
        $yt = YoutubeMeta::id((string) $request->query('link', ''));
        if ($yt === null) {
            return Problem::make(422, 'Not a YouTube link', __('learn.error.bad_youtube'));
        }
        $videoId = $this->subtitles->videoId($yt);

        return response()->json(['youtube_id' => $yt, 'thumbnail' => YoutubeMeta::thumbnail($yt)] + app(YoutubeMeta::class)->fetch($yt) + ['video_id' => $videoId, 'revisions' => $videoId === null ? ['en' => [], 'fa' => []] : $this->subtitles->forVideo($videoId)]);
    }

    /** Revisions for an existing step, with the current pick, for the picker. */
    public function choices(Request $request, int $id, int $step): JsonResponse
    {
        $row = DB::table('roadmaps')->where('id', $id)->first();
        abort_if($row === null || ! (RoadmapAccess::canEdit($request->user(), $row) || RoadmapAccess::canModerate($request->user())), 404);
        $st = DB::table('roadmap_steps')->where('id', $step)->where('roadmap_id', $id)->first();
        abort_if($st === null, 404);

        return response()->json(['video_id' => $st->video_id, 'chosen' => ['en' => $st->rev_en_id, 'fa' => $st->rev_fa_id], 'revisions' => $st->video_id === null ? ['en' => [], 'fa' => []] : $this->subtitles->forVideo((int) $st->video_id)]);
    }

    /** First cues of a revision of a video. */
    public function cues(Request $request, int $revision): JsonResponse
    {
        $videoId = (int) $request->query('video', 0);

        return response()->json(['cues' => $this->subtitles->preview($revision, $videoId, 10)]);
    }

    // ---- validation ------------------------------------------------------------------------------------------

    /** @return array<string, mixed> */
    private function validated(Request $request, bool $creating): array
    {
        $d = $request->validate([
            'title_fa' => ['nullable', 'string', 'max:200'], 'title_en' => ['nullable', 'string', 'max:200'], 'summary_fa' => ['nullable', 'string', 'max:600'], 'summary_en' => ['nullable', 'string', 'max:600'],
            'description_fa' => ['nullable', 'string', 'max:12000'], 'description_en' => ['nullable', 'string', 'max:12000'], 'level' => ['required', 'in:'.implode(',', config('roadmaps.levels'))],
            'estimated_hours' => ['nullable', 'integer', 'between:0,5000'], 'cover_url' => ['nullable', 'url:https', 'max:500'], 'tags' => ['nullable', 'string', 'max:400'],
            'category_id' => ['nullable', 'integer', 'exists:roadmap_categories,id'], 'suggested_category' => ['nullable', 'string', 'max:150'],
            'prerequisites' => ['nullable', 'array', 'max:8'], 'prerequisites.*' => ['integer'], 'featured' => ['nullable', 'boolean'],
        ]);
        $d['tags'] = array_values(array_filter(array_map('trim', preg_split('/[,،\n]+/u', (string) ($d['tags'] ?? '')) ?: [])));
        if ($creating) {
            unset($d['prerequisites']);
        } elseif (! array_key_exists('prerequisites', $d)) {
            $d['prerequisites'] = [];
        }
        if (! $this->admin($request)) {
            unset($d['featured']);   // only admins feature roadmaps
        } else {
            $d['featured'] = $request->boolean('featured');
        }

        return $d;
    }

    /** @return array<string, mixed> */
    private function sectionRules(): array
    {
        return ['title_fa' => ['nullable', 'string', 'max:200'], 'title_en' => ['nullable', 'string', 'max:200'], 'description_fa' => ['nullable', 'string', 'max:1000'], 'description_en' => ['nullable', 'string', 'max:1000']];
    }

    /** @return array<string, mixed> */
    private function stepData(Request $request): array
    {
        $d = $request->validate([
            'title_fa' => ['nullable', 'string', 'max:250'], 'title_en' => ['nullable', 'string', 'max:250'], 'notes_fa' => ['nullable', 'string', 'max:8000'], 'notes_en' => ['nullable', 'string', 'max:8000'],
            'practice_fa' => ['nullable', 'string', 'max:4000'], 'practice_en' => ['nullable', 'string', 'max:4000'], 'duration_s' => ['nullable', 'integer', 'between:0,86400'],
            'rev_en_id' => ['nullable', 'integer'], 'rev_fa_id' => ['nullable', 'integer'], 'links_text' => ['nullable', 'string', 'max:1500'], 'refresh' => ['nullable', 'boolean'],
        ]);
        $links = [];
        foreach (preg_split('/\r?\n/', (string) ($d['links_text'] ?? '')) ?: [] as $line) {
            $line = trim($line);
            if ($line === '') {
                continue;
            }
            [$label, $url] = str_contains($line, '|') ? array_map('trim', explode('|', $line, 2)) : ['', $line];
            $links[] = ['label' => $label, 'url' => $url];
        }
        unset($d['links_text']);

        return $d + ['links' => $links];
    }

    private function message(\Throwable $e): string
    {
        $params = $e instanceof RoadmapInvalid ? $e->params : [];
        $key = 'learn.error.'.$e->getMessage();
        $text = __($key, $params);

        return $text === $key ? __('learn.error.generic') : $text;
    }
}
