<?php

namespace App\Http\Controllers\Admin;

use App\Domain\Roadmaps\CategoryBuilder;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Domain\Roadmaps\RoadmapForbidden;
use App\Domain\Roadmaps\RoadmapInvalid;
use App\Domain\Roadmaps\Synonyms;
use App\Domain\Roadmaps\VersionConflict;
use App\Domain\Site\Audit;
use App\Http\Controllers\Controller;
use App\Support\Problem;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\View\View;

/** Admin-only parts of the roadmaps area: the category tree and the search synonyms. Roles are route middleware; every change is audited. */
class RoadmapAdminController extends Controller
{
    public function __construct(private readonly CategoryBuilder $categories, private readonly RoadmapCatalog $catalog) {}

    public function categories(): View
    {
        return view('admin.roadmap-categories', ['tree' => $this->catalog->tree('en', false), 'token' => CategoryBuilder::token()]);
    }

    public function categorySave(Request $request, ?int $id = null): RedirectResponse
    {
        $d = $request->validate([
            'name_fa' => ['required', 'string', 'max:150'], 'name_en' => ['required', 'string', 'max:150'], 'description_fa' => ['nullable', 'string', 'max:1000'], 'description_en' => ['nullable', 'string', 'max:1000'],
            'icon' => ['nullable', 'string', 'max:40'], 'parent_id' => ['nullable', 'integer'], 'published' => ['nullable', 'boolean'],
        ]);
        $d['published'] = $request->boolean('published');

        return $this->guard(function () use ($request, $id, $d): void {
            if ($id === null) {
                $this->categories->create($request->user(), $d);
            } else {
                $this->categories->update($request->user(), $id, (int) $request->input('v', 0), $d);
            }
        });
    }

    public function categoryDelete(Request $request, int $id): RedirectResponse
    {
        return $this->guard(fn () => $this->categories->delete($request->user(), $id));
    }

    /** Whole-tree reorder/move from drag and drop (or the keyboard buttons): JSON {token, items: [{id, parent_id}]} in display order. */
    public function categoryTree(Request $request): JsonResponse
    {
        $d = $request->validate(['token' => ['required', 'string', 'max:64'], 'items' => ['required', 'array', 'max:2000'], 'items.*.id' => ['required', 'integer'], 'items.*.parent_id' => ['nullable', 'integer']]);
        try {
            $this->categories->saveTree($request->user(), $d['token'], $d['items']);
        } catch (VersionConflict) {
            return Problem::make(409, 'Conflict', __('learn.error.conflict'));
        } catch (RoadmapInvalid|RoadmapForbidden $e) {
            return Problem::make(422, 'Rejected', __('learn.error.'.$e->getMessage()));
        }

        return response()->json(['ok' => true, 'token' => CategoryBuilder::token()]);
    }

    public function synonyms(): View
    {
        return view('admin.roadmap-synonyms', ['rows' => DB::table('roadmap_synonyms')->orderBy('id')->get(), 'builtin' => Synonyms::groups()]);
    }

    public function synonymSave(Request $request, ?int $id = null): RedirectResponse
    {
        $d = $request->validate(['terms' => ['required', 'string', 'max:600']]);
        $d['enabled'] = $request->boolean('enabled', true);
        if (count(array_filter(array_map('trim', preg_split('/[,\n،;]+/u', $d['terms']) ?: []))) < 2) {
            return back()->withErrors(['terms' => 'Give at least two terms, separated by commas.']);
        }
        if ($id === null) {
            $id = (int) DB::table('roadmap_synonyms')->insertGetId($d + ['created_at' => now(), 'updated_at' => now()]);
        } else {
            DB::table('roadmap_synonyms')->where('id', $id)->update($d + ['updated_at' => now()]);
        }
        Synonyms::flush();
        Audit::log($request->user(), 'roadmap.synonyms.save', 'roadmap_synonym', $id, null, $d);

        return back()->with('status', 'saved');
    }

    public function synonymDelete(Request $request, int $id): RedirectResponse
    {
        DB::table('roadmap_synonyms')->where('id', $id)->delete();
        Synonyms::flush();
        Audit::log($request->user(), 'roadmap.synonyms.delete', 'roadmap_synonym', $id);

        return back()->with('status', 'saved');
    }

    private function guard(callable $run): RedirectResponse
    {
        try {
            $run();
        } catch (VersionConflict) {
            return back()->withInput()->withErrors(['roadmap' => __('learn.error.conflict')]);
        } catch (RoadmapInvalid|RoadmapForbidden $e) {
            return back()->withInput()->withErrors(['roadmap' => __('learn.error.'.$e->getMessage())]);
        }

        return back()->with('status', 'saved');
    }
}
