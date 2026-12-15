<?php

namespace App\Http\Controllers\Api;

use App\Domain\Library\LibraryService;
use App\Http\Controllers\Controller;
use App\Http\Requests\PutLibraryTrackRequest;
use App\Http\Requests\PutLibraryVideoRequest;
use App\Support\Problem;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;

/** The signed-in user's private library. Only the caller's own rows are ever queried (owner only). */
class LibraryController extends Controller
{
    public function index(Request $request, LibraryService $library): JsonResponse
    {
        $d = $request->validate(['since' => ['nullable', 'integer', 'min:0'], 'limit' => ['nullable', 'integer', 'between:1,200']]);

        return response()->json($library->pull($request->user()->id, (int) ($d['since'] ?? 0), (int) ($d['limit'] ?? config('hub.library.page_size'))));
    }

    public function putVideo(PutLibraryVideoRequest $request, LibraryService $library, string $ytId): JsonResponse
    {
        $r = $library->putVideo($request->user()->id, $ytId, $request->validated('device_id'), $request->validated('hlc'), $request->isDeletion(), $request->validated('video'));

        return response()->json($r);
    }

    public function putTrack(PutLibraryTrackRequest $request, LibraryService $library, string $ytId, string $lang, string $trackId): JsonResponse
    {
        $r = $library->putTrack($request->user()->id, $ytId, $lang, $trackId, $request->validated('device_id'), $request->validated('hlc'), $request->isDeletion(),
            $request->validated('content'), $request->meta());

        return response()->json($r);
    }

    public function track(Request $request, LibraryService $library, string $ytId, string $lang, string $trackId): Response|JsonResponse
    {
        $t = $library->track($request->user()->id, $ytId, $lang, $trackId);
        if ($t === null) {
            return Problem::make(404, 'Not found');
        }
        $headers = ['ETag' => '"'.$t['hash'].'"', 'X-Hlc' => $t['hlc'], 'X-Device-Id' => $t['device_id'], 'Cache-Control' => 'private, no-cache', 'Content-Type' => 'text/vtt; charset=utf-8'];
        if (trim((string) $request->header('If-None-Match'), '"') === $t['hash'] || $request->header('If-None-Match') === 'W/"'.$t['hash'].'"') {
            return response('', 304, $headers);
        }

        return response($t['vtt'], 200, $headers);
    }
}
