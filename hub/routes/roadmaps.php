<?php

use App\Http\Controllers\Admin\RoadmapAdminController;
use App\Http\Controllers\Web\LearnController;
use App\Http\Controllers\Web\LearnMeController;
use App\Http\Controllers\Web\RoadmapBuilderController;
use Illuminate\Cookie\Middleware\AddQueuedCookiesToResponse;
use Illuminate\Foundation\Http\Middleware\VerifyCsrfToken;
use Illuminate\Session\Middleware\StartSession;
use Illuminate\Support\Facades\Route;
use Illuminate\View\Middleware\ShareErrorsFromSession;

// Learning roadmaps. Included from routes/web.php. Public pages are anonymous and cacheable (fa at the root, en under /en).
Route::withoutMiddleware([StartSession::class, ShareErrorsFromSession::class, VerifyCsrfToken::class, AddQueuedCookiesToResponse::class])->group(function (): void {
    foreach (['fa' => '', 'en' => '/en'] as $lang => $prefix) {
        $get = fn (string $uri, string $action, string $name, array $where = []) => Route::get($prefix.'/learn'.$uri, [LearnController::class, $action])->defaults('lang', $lang)->where($where)->name("learn.$lang.$name");
        $get('', 'index', 'index');
        $get('/suggest', 'suggest', 'suggest')->middleware('throttle:roadmap-suggest');
        $get('/c/{category}', 'category', 'category', ['category' => '[a-z0-9-]+']);
        $get('/{slug}', 'roadmap', 'roadmap', ['slug' => '(?!(?:c|suggest|me|my)$)[a-z0-9-]+']);
        $get('/{slug}/lesson/{step}', 'lesson', 'lesson', ['slug' => '[a-z0-9-]+', 'step' => '[0-9]+']);
        $get('/{slug}/lesson/{step}/{track}.{ext}', 'subtitle', 'subtitle', ['slug' => '[a-z0-9-]+', 'step' => '[0-9]+', 'track' => 'en|fa', 'ext' => 'vtt|srt']);
    }
});

// Personal side of the public pages (session): progress and "For you". Never cached.
Route::prefix('learn/me')->group(function (): void {
    Route::get('state', [LearnMeController::class, 'state'])->middleware('throttle:roadmap-progress');
    Route::get('for-you', [LearnMeController::class, 'forYou'])->middleware('throttle:roadmap-progress');
    Route::post('progress', [LearnMeController::class, 'mark'])->middleware(['auth', 'not.banned', 'throttle:roadmap-progress']);
});

// The same builder for users (own community roadmaps) and the admin area (all roadmaps; official ones are admin-only to edit).
$builder = function (string $scope): void {
    $c = RoadmapBuilderController::class;
    $add = fn ($route) => $route->defaults('scope', $scope);
    $add(Route::get('/', [$c, 'index']));
    $add(Route::get('new', [$c, 'create']));
    $add(Route::post('/', [$c, 'store']))->middleware('throttle:10,60');
    $add(Route::get('lookup', [$c, 'lookup']))->middleware('throttle:60,1');
    $add(Route::get('cues/{revision}', [$c, 'cues']))->whereNumber('revision')->middleware('throttle:60,1');
    $add(Route::get('{id}', [$c, 'edit']))->whereNumber('id');
    $add(Route::get('{id}/preview', [$c, 'preview']))->whereNumber('id');
    $add(Route::get('{id}/steps/{step}/choices', [$c, 'choices']))->whereNumber(['id', 'step']);
    $add(Route::post('{id}/{action}/{target?}', [$c, 'act']))->whereNumber(['id', 'target'])->middleware('throttle:roadmap-edit')
        ->where('action', 'save|publish|unpublish|section-add|section-update|section-delete|step-add|step-update|step-delete|reorder-sections|reorder-steps|delete|duplicate|feature|hide|unhide|promote');
};
Route::middleware(['auth', 'verified', 'not.banned'])->prefix('learn/my')->group(fn () => $builder('user'));
Route::middleware(['auth', 'not.banned', 'admin'])->prefix('admin/roadmaps')->group(function () use ($builder): void {
    Route::middleware('role:admin')->group(function (): void {
        Route::get('categories', [RoadmapAdminController::class, 'categories']);
        Route::post('categories', [RoadmapAdminController::class, 'categorySave']);
        Route::post('categories/tree', [RoadmapAdminController::class, 'categoryTree']);
        Route::post('categories/{id}', [RoadmapAdminController::class, 'categorySave'])->whereNumber('id');
        Route::post('categories/{id}/delete', [RoadmapAdminController::class, 'categoryDelete'])->whereNumber('id')->middleware('admin.recent');
        Route::get('synonyms', [RoadmapAdminController::class, 'synonyms']);
        Route::post('synonyms', [RoadmapAdminController::class, 'synonymSave']);
        Route::post('synonyms/{id}', [RoadmapAdminController::class, 'synonymSave'])->whereNumber('id');
        Route::post('synonyms/{id}/delete', [RoadmapAdminController::class, 'synonymDelete'])->whereNumber('id');
    });
    Route::middleware('role:moderator')->group(fn () => $builder('admin'));
});
