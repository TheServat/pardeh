<?php

namespace App\Http\Controllers\Api;

use App\Domain\Sync\SyncService;
use App\Http\Controllers\Controller;
use App\Http\Requests\SyncPushRequest;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

class SyncController extends Controller
{
    public function push(SyncPushRequest $request, SyncService $sync): JsonResponse
    {
        $user = $request->user();
        $result = $sync->push($user->id, $request->validated('device_id'), $request->validated('changes'));
        $sync->touchDevice($user->id, $user->currentAccessToken()->id ?? null);

        return response()->json($result);
    }

    public function pull(Request $request, SyncService $sync): JsonResponse
    {
        $d = $request->validate(['since' => ['nullable', 'integer', 'min:0'], 'limit' => ['nullable', 'integer', 'between:1,500']]);
        $user = $request->user();
        $sync->touchDevice($user->id, $user->currentAccessToken()->id ?? null);

        return response()->json($sync->pull($user->id, (int) ($d['since'] ?? 0), (int) ($d['limit'] ?? 200)));
    }

    public function status(Request $request, SyncService $sync): JsonResponse
    {
        return response()->json($sync->status($request->user()->id));
    }
}
