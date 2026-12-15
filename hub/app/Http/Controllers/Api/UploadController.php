<?php

namespace App\Http\Controllers\Api;

use App\Domain\Content\RevisionService;
use App\Domain\Content\TrackResolver;
use App\Domain\Identity\VideoMatcher;
use App\Http\Controllers\Controller;
use App\Http\Requests\UploadRequest;
use App\Http\Resources\Presenter;
use App\Models\Track;
use App\Models\Video;
use App\Support\Problem;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;

class UploadController extends Controller
{
    /**
     * One call for the desktop app: resolve or create the video from its identifiers, then store the revision.
     * Private videos are never sent by a compliant client; a request that says `private` is refused outright, so the
     * server cannot end up holding content the user marked private.
     */
    public function __invoke(UploadRequest $request, VideoMatcher $matcher, TrackResolver $tracks, RevisionService $revisions): JsonResponse
    {
        Gate::authorize('contribute', Video::class);
        if ($request->boolean('private')) {
            return Problem::make(422, 'Private content must not be uploaded', 'Do not send videos marked private: the server never receives them.');
        }
        $data = $request->validated();
        $user = $request->user();

        return DB::transaction(function () use ($data, $request, $matcher, $tracks, $revisions, $user): JsonResponse {
            $video = $matcher->resolve($data['video'], ['title' => $data['video']['title'], 'channel' => $data['video']['channel'] ?? null, 'duration_s' => $data['video']['duration_s'] ?? null], $user->id)['video'];
            abort_if($video->hidden_at !== null, 404);
            $track = $tracks->resolve($video, Track::KINDS[$data['kind']], $data['language']);
            $result = $revisions->store($track, $user->id, $data['content'], $data['parent_id'] ?? null, $request->meta());

            return response()->json([
                'video' => Presenter::video($video->refresh()), 'track_id' => $track->id,
                'revision' => Presenter::revision($result['revision'], $track->fresh()?->default_revision_id), 'created' => $result['created'],
            ], $result['created'] ? 201 : 200);
        });
    }
}
