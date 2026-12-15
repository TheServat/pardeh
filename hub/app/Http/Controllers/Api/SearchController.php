<?php

namespace App\Http\Controllers\Api;

use App\Domain\Search\SearchService;
use App\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

class SearchController extends Controller
{
    public function search(Request $request, SearchService $search): JsonResponse
    {
        $d = $request->validate([
            'q' => ['required', 'string', 'max:200'], 'cursor' => ['nullable', 'string', 'max:200'], 'limit' => ['nullable', 'integer', 'between:1,50'],
            'language' => ['nullable', 'string', 'max:8'], 'platform' => ['nullable', 'integer', 'between:0,5'],
            'min_duration' => ['nullable', 'integer', 'min:0'], 'max_duration' => ['nullable', 'integer', 'min:0'],
            'has_summary' => ['nullable', 'boolean'], 'sort' => ['nullable', 'in:relevance,latest,top'],
        ]);
        $filters = array_intersect_key($d, array_flip(['language', 'platform', 'min_duration', 'max_duration', 'has_summary', 'sort']));

        return response()->json($search->search($d['q'], $filters, $d['cursor'] ?? null, isset($d['limit']) ? (int) $d['limit'] : null));
    }

    public function suggest(Request $request, SearchService $search): JsonResponse
    {
        $d = $request->validate(['q' => ['required', 'string', 'max:60']]);

        return response()->json(['suggestions' => $search->suggest($d['q'])]);
    }
}
