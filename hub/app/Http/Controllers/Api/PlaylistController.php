<?php

namespace App\Http\Controllers\Api;

use App\Domain\Content\PlaylistService;
use App\Http\Controllers\Controller;
use App\Http\Requests\PlaylistRequest;
use App\Models\Playlist;
use App\Support\Cursor;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;

class PlaylistController extends Controller
{
    public function index(Request $request): JsonResponse
    {
        $data = $request->validate(['cursor' => ['nullable', 'string', 'max:200'], 'limit' => ['nullable', 'integer', 'between:1,50']]);
        $limit = (int) ($data['limit'] ?? 20);
        $after = Cursor::decode($data['cursor'] ?? null);
        $q = DB::table('playlists')->join('users', 'users.id', '=', 'playlists.user_id')->whereNull('playlists.hidden_at')
            ->orderByDesc('playlists.id')->limit($limit + 1)->select('playlists.*', 'users.name as author');
        if ($after !== null && isset($after[0]) && is_int($after[0])) {
            $q->where('playlists.id', '<', $after[0]);
        }
        $rows = $q->get();
        $next = $rows->count() > $limit ? Cursor::encode([(int) $rows[$limit - 1]->id]) : null;

        return response()->json(['items' => $rows->take($limit)->map(fn ($p) => self::summary($p))->values()->all(), 'next_cursor' => $next]);
    }

    public function show(Request $request, Playlist $playlist, PlaylistService $service): JsonResponse
    {
        Gate::forUser($request->user('sanctum'))->authorize('view', $playlist);
        $owner = $playlist->owner;

        return response()->json(['id' => $playlist->id, 'title' => $playlist->title, 'description' => $playlist->description, 'author' => $owner?->name,
            'imports' => $playlist->imports, 'items' => $service->items($playlist)]);
    }

    public function store(PlaylistRequest $request, PlaylistService $service): JsonResponse
    {
        Gate::authorize('create', Playlist::class);
        $d = $request->validated();
        $playlist = $service->publish($request->user(), $d['title'], $d['description'] ?? null, $d['items']);

        return response()->json(['id' => $playlist->id, 'title' => $playlist->title, 'items' => $playlist->items_count], 201);
    }

    public function destroy(Playlist $playlist): JsonResponse
    {
        Gate::authorize('delete', $playlist);
        $playlist->delete();

        return response()->json(null, 204);
    }

    /** Counts an import; the client copies the items from GET /playlists/{id}. */
    public function import(Request $request, Playlist $playlist, PlaylistService $service): JsonResponse
    {
        Gate::forUser($request->user('sanctum'))->authorize('view', $playlist);
        $service->countImport($playlist);

        return response()->json(['items' => $service->items($playlist)]);
    }

    /** @return array<string, mixed> */
    private static function summary(object $p): array
    {
        return ['id' => (int) $p->id, 'title' => $p->title, 'description' => $p->description, 'author' => $p->author, 'items' => (int) $p->items_count, 'imports' => (int) $p->imports];
    }
}
