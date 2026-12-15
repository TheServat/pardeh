<?php

namespace App\Http\Controllers\Api;

use App\Domain\Content\DefaultSelector;
use App\Domain\Content\RevisionReader;
use App\Domain\Content\RevisionService;
use App\Http\Controllers\Controller;
use App\Http\Requests\RevisionStoreRequest;
use App\Http\Requests\SelectionRequest;
use App\Http\Resources\Presenter;
use App\Models\Revision;
use App\Models\Track;
use App\Support\Bin;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Gate;

class TrackController extends Controller
{
    /** The fork tree of a track with ratings. */
    public function show(Track $track): JsonResponse
    {
        abort_if($track->video()->whereNotNull('hidden_at')->exists(), 404);
        $revisions = $track->revisions()->whereNull('hidden_at')->orderBy('id')->get();

        return response()->json(Presenter::track($track) + ['revisions' => $revisions->map(fn (Revision $r) => Presenter::revision($r, $track->default_revision_id))->all()]);
    }

    /** The default revision, the caller's remembered pick, or `?revision=` as raw VTT / Markdown / text. */
    public function content(Request $request, Track $track, DefaultSelector $selector, RevisionReader $reader): Response
    {
        $user = $request->user('sanctum');
        $request->validate(['revision' => ['nullable', 'integer', 'min:1']]);
        abort_if($track->video()->whereNotNull('hidden_at')->exists(), 404);
        $id = $request->query('revision') !== null ? (int) $request->query('revision') : $selector->forUser($user?->id, $track);
        $revision = $id === null ? null : $track->revisions()->find($id);
        abort_if($revision === null, 404);
        Gate::forUser($user)->authorize('view', $revision);

        $etag = '"'.bin2hex(Bin::r($revision->content_hash)).'"';
        if ($request->header('If-None-Match') === $etag) {
            return response()->noContent(304)->setEtag(trim($etag, '"'));
        }
        $type = match ($track->kind) {
            Track::SUBTITLE => 'text/vtt', Track::SUMMARY => 'text/markdown', default => 'text/plain',
        };

        return response($reader->fullText($revision), 200, ['Content-Type' => $type.'; charset=utf-8', 'ETag' => $etag, 'X-Revision-Id' => (string) $revision->id]);
    }

    /** Uploads a revision; with `parent_id` it is a child (a fork when the parent is somebody else's). */
    public function store(RevisionStoreRequest $request, Track $track, RevisionService $revisions): JsonResponse
    {
        Gate::authorize('contribute', $track);
        $result = $revisions->store($track, $request->user()->id, $request->validated('content'), $request->validated('parent_id'), $request->meta());
        $revision = $result['revision'];
        $fork = $revision->parent_id !== null
            && Revision::query()->whereKey($revision->parent_id)->where('user_id', '!=', $request->user()->id)->exists();

        return response()->json(Presenter::revision($revision, $track->fresh()?->default_revision_id) + ['created' => $result['created'], 'fork' => $fork], $result['created'] ? 201 : 200);
    }

    /** Remembers which revision this user wants for the track. */
    public function select(SelectionRequest $request, Track $track, DefaultSelector $selector): JsonResponse
    {
        $selector->choose($request->user()->id, $track, (int) $request->validated('revision_id'));

        return response()->json(['track_id' => $track->id, 'revision_id' => (int) $request->validated('revision_id')]);
    }
}
