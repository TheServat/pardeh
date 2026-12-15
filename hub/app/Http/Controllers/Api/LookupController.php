<?php

namespace App\Http\Controllers\Api;

use App\Domain\Identity\VideoMatcher;
use App\Http\Controllers\Controller;
use App\Http\Requests\LookupRequest;
use App\Http\Resources\Presenter;
use App\Models\Video;
use Illuminate\Http\JsonResponse;

class LookupController extends Controller
{
    public function __invoke(LookupRequest $request, VideoMatcher $matcher): JsonResponse
    {
        $matches = $matcher->lookup($request->validated());
        $videos = Video::query()->whereIn('id', array_column($matches, 'video_id'))->whereNull('hidden_at')->get()->keyBy('id');
        $out = [];
        foreach ($matches as $m) {
            if (isset($videos[$m['video_id']])) {
                $out[] = ['video' => Presenter::video($videos[$m['video_id']]), 'confidence' => $m['confidence'], 'via' => $m['via'], 'shift_s' => $m['shift_s']];
            }
        }

        return response()->json(['matches' => $out]);
    }
}
