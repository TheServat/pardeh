<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Social\Leaderboard;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

/** Top producers per Tehran day, week, Solar Hijri month or all time, read from the stored aggregate (see docs/hub.md, Leaderboard). */
class LeaderboardController extends Controller
{
    /** Public and identical for everybody, so the CDN may cache it. The caller's own rank is a separate authenticated call. */
    public function __invoke(Request $request, Leaderboard $board): JsonResponse
    {
        $d = $request->validate(['period' => ['nullable', 'in:day,week,month,all']]);
        $page = $board->page($d['period'] ?? 'all');

        return response()->json(['period' => $page['period'], 'start' => $page['start'], 'end' => $page['end'], 'items' => $page['items']]);
    }

    /** GET /me/leaderboard: the caller's own row (rank, points, breakdown, trend) or null when they have no points yet. */
    public function mine(Request $request, Leaderboard $board): JsonResponse
    {
        $d = $request->validate(['period' => ['nullable', 'in:day,week,month,all']]);
        $page = $board->page($d['period'] ?? 'all', $request->user(), 1);

        return response()->json(['period' => $page['period'], 'me' => $page['me']]);
    }
}
