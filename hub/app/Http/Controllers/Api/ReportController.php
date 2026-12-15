<?php

namespace App\Http\Controllers\Api;

use App\Domain\Moderation\ReportService;
use App\Http\Controllers\Controller;
use App\Http\Requests\ReportRequest;
use Illuminate\Http\JsonResponse;

class ReportController extends Controller
{
    /** One report per user per target (merged by ReportService), so double submits and retries are harmless. */
    public function store(ReportRequest $request, ReportService $reports): JsonResponse
    {
        $d = $request->validated();
        $reports->file($request->user()->id, (string) $request->ip(), $d, $d['reason'], $d['note'] ?? null);

        return response()->json(['ok' => true], 202);
    }
}
