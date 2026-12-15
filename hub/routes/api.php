<?php

use App\Http\Controllers\Api\DeviceController;
use App\Http\Controllers\Api\FollowController;
use App\Http\Controllers\Api\LeaderboardController;
use App\Http\Controllers\Api\LibraryController;
use App\Http\Controllers\Api\LookupController;
use App\Http\Controllers\Api\MeController;
use App\Http\Controllers\Api\MessengerWebhookController;
use App\Http\Controllers\Api\PlaylistController;
use App\Http\Controllers\Api\ReportController;
use App\Http\Controllers\Api\RoadmapController;
use App\Http\Controllers\Api\RevisionController;
use App\Http\Controllers\Api\SearchController;
use App\Http\Controllers\Api\SyncController;
use App\Http\Controllers\Api\TrackController;
use App\Http\Controllers\Api\UploadController;
use App\Http\Controllers\Api\VideoController;
use Illuminate\Support\Facades\Route;

// Every route below declares its access explicitly: public (rate limited by address), or auth:sanctum with policies.
Route::prefix('v1')->group(function (): void {
    Route::post('lookup', LookupController::class)->middleware('throttle:lookup');

    Route::middleware('throttle:read')->group(function (): void {
        Route::get('videos/{video}', [VideoController::class, 'show']);
        Route::get('latest', [VideoController::class, 'latest']);
        Route::get('trending', [VideoController::class, 'trending']);
        Route::get('tracks/{track}', [TrackController::class, 'show']);
        Route::get('tracks/{track}/content', [TrackController::class, 'content']);
        Route::get('search', [SearchController::class, 'search']);
        Route::get('playlists', [PlaylistController::class, 'index']);
        Route::get('playlists/{playlist}', [PlaylistController::class, 'show']);
        Route::get('leaderboard', LeaderboardController::class);
        Route::get('users/{username}/followers', [FollowController::class, 'followers'])->where('username', '[A-Za-z][A-Za-z0-9_.]{2,19}');
        Route::get('users/{username}/following', [FollowController::class, 'following'])->where('username', '[A-Za-z][A-Za-z0-9_.]{2,19}');
    });
    // Learning roadmaps (public, curated and community; hidden content never appears).
    Route::middleware('throttle:read')->prefix('roadmaps')->group(function (): void {
        Route::get('categories', [RoadmapController::class, 'categories']);
        Route::get('/', [RoadmapController::class, 'index']);
        Route::get('suggest', [RoadmapController::class, 'suggest'])->middleware('throttle:roadmap-suggest');
        Route::get('{slug}', [RoadmapController::class, 'show'])->where('slug', '(?!(?:categories|suggest)$)[a-z0-9-]+');
    });
    Route::get('search/suggest', [SearchController::class, 'suggest'])->middleware('throttle:suggest');
    Route::post('videos/{video}/downloads', [VideoController::class, 'download'])->middleware('throttle:counter');

    // Bale bot webhook: the secret in the path is the credential (Bale has no secret-token header).
    Route::post('webhooks/bale/{secret}', MessengerWebhookController::class)->middleware('throttle:messenger-webhook');

    Route::post('device/code', [DeviceController::class, 'code'])->middleware('throttle:device');
    Route::post('device/token', [DeviceController::class, 'token'])->middleware('throttle:device-poll');

    Route::middleware(['auth:sanctum', 'token.slide', 'not.banned', 'username.set', 'throttle:write'])->group(function (): void {
        Route::get('me', [MeController::class, 'show']);
        Route::put('me/username', [MeController::class, 'username']);
        Route::get('me/devices', [MeController::class, 'devices']);
        Route::get('me/leaderboard', [LeaderboardController::class, 'mine']);
        Route::get('me/feed', [FollowController::class, 'feed']);
        Route::post('users/{username}/follow', [FollowController::class, 'follow'])->where('username', '[A-Za-z][A-Za-z0-9_.]{2,19}');
        Route::delete('users/{username}/follow', [FollowController::class, 'unfollow'])->where('username', '[A-Za-z][A-Za-z0-9_.]{2,19}');
        Route::delete('me/devices/{device}', [MeController::class, 'revoke'])->whereNumber('device');
        Route::get('me/export', [MeController::class, 'export']);
        Route::delete('me', [MeController::class, 'destroy']);
        Route::post('me/logout', [MeController::class, 'logout']);

        Route::get('me/roadmaps/progress', [RoadmapController::class, 'progress']);
        Route::put('me/roadmaps/steps/{step}/progress', [RoadmapController::class, 'mark'])->whereNumber('step');

        Route::post('uploads', UploadController::class)->middleware('idempotent');
        Route::post('tracks/{track}/revisions', [TrackController::class, 'store'])->middleware('idempotent');
        Route::put('tracks/{track}/selection', [TrackController::class, 'select']);
        Route::post('revisions/{revision}/votes', [RevisionController::class, 'vote']);
        Route::post('playlists', [PlaylistController::class, 'store'])->middleware('idempotent');
        Route::delete('playlists/{playlist}', [PlaylistController::class, 'destroy']);
        Route::post('playlists/{playlist}/imports', [PlaylistController::class, 'import']);
        Route::post('reports', [ReportController::class, 'store']);
    });
});

// Private sync (per-user, never public): own rate limit, gzip request/response bodies, idempotent pushes.
Route::prefix('v1/sync')->middleware(['auth:sanctum', 'token.slide', 'not.banned', 'gzip.in', 'throttle:sync', 'gzip.out'])->group(function (): void {
    Route::post('push', [SyncController::class, 'push'])->middleware('idempotent');
    Route::get('pull', [SyncController::class, 'pull']);
    Route::get('status', [SyncController::class, 'status']);
});

// Private library: the user's own subtitle tracks for YouTube videos (owner only, never public, independent of sharing).
Route::prefix('v1/me/library')->middleware(['auth:sanctum', 'token.slide', 'not.banned', 'gzip.in', 'throttle:library', 'gzip.out'])->group(function (): void {
    Route::get('/', [LibraryController::class, 'index']);
    Route::put('videos/{ytId}', [LibraryController::class, 'putVideo'])->where('ytId', '[A-Za-z0-9_-]{6,20}');
    Route::put('videos/{ytId}/tracks/{lang}/{trackId}', [LibraryController::class, 'putTrack'])
        ->where(['ytId' => '[A-Za-z0-9_-]{6,20}', 'lang' => '[a-z]{2,3}(?:-[A-Za-z0-9]{1,8})?', 'trackId' => '[A-Za-z0-9._-]{1,40}']);
    Route::get('videos/{ytId}/tracks/{lang}/{trackId}', [LibraryController::class, 'track'])
        ->where(['ytId' => '[A-Za-z0-9_-]{6,20}', 'lang' => '[a-z]{2,3}(?:-[A-Za-z0-9]{1,8})?', 'trackId' => '[A-Za-z0-9._-]{1,40}']);
});
