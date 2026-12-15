<?php

namespace App\Http\Controllers\Api;

use App\Domain\Content\VoteService;
use App\Http\Controllers\Controller;
use App\Http\Requests\VoteRequest;
use App\Http\Resources\Presenter;
use App\Models\Revision;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\Gate;

class RevisionController extends Controller
{
    public function vote(VoteRequest $request, Revision $revision, VoteService $votes): JsonResponse
    {
        Gate::authorize('vote', $revision);
        $updated = $votes->vote($revision->id, $request->user(), (int) $request->validated('stars'));

        return response()->json(Presenter::revision($updated, $updated->track?->default_revision_id));
    }
}
