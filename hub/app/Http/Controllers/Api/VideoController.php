<?php

namespace App\Http\Controllers\Api;

use App\Domain\Content\Counters;
use App\Domain\Content\VideoLists;
use App\Http\Controllers\Controller;
use App\Http\Resources\Presenter;
use App\Models\Track;
use App\Models\Video;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Gate;

class VideoController extends Controller
{
    public function show(Request $request, Video $video): JsonResponse
    {
        Gate::forUser($request->user('sanctum'))->authorize('view', $video);

        return response()->json(Presenter::video($video) + ['tracks' => $video->tracks()->whereNotNull('default_revision_id')->get()->map(fn (Track $t) => Presenter::track($t))->all()]);
    }

    public function latest(Request $request, VideoLists $lists): JsonResponse
    {
        $data = $request->validate(['cursor' => ['nullable', 'string', 'max:200'], 'limit' => ['nullable', 'integer', 'between:1,50'], 'language' => ['nullable', 'string', 'max:8']]);

        return response()->json($lists->latest($data['cursor'] ?? null, (int) ($data['limit'] ?? 20), $data['language'] ?? null));
    }

    public function trending(Request $request, VideoLists $lists): JsonResponse
    {
        $data = $request->validate(['cursor' => ['nullable', 'string', 'max:200'], 'limit' => ['nullable', 'integer', 'between:1,50'], 'language' => ['nullable', 'string', 'max:8']]);

        return response()->json($lists->trending($data['cursor'] ?? null, (int) ($data['limit'] ?? 20), 7, $data['language'] ?? null));
    }

    /** Download counter: one upsert into the daily aggregate, no per-event row. */
    public function download(Video $video, Counters $counters): JsonResponse
    {
        abort_if($video->hidden_at !== null, 404);
        $counters->hit($video->id, Counters::DOWNLOAD);

        return response()->json(['ok' => true], 202);
    }
}
