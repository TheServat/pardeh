<?php

use App\Http\Controllers\Admin\AdminController;
use App\Http\Controllers\Admin\ContentController;
use App\Http\Controllers\Admin\ModerationController;
use App\Http\Controllers\Admin\SecurityController;
use App\Http\Controllers\Web\AccountController;
use App\Http\Controllers\Web\AuthController;
use App\Http\Controllers\Web\CommunityActions;
use App\Http\Controllers\Web\CommunityController;
use App\Http\Controllers\Web\DeviceApprovalController;
use App\Http\Controllers\Web\KelidController;
use App\Http\Controllers\Web\AvatarController;
use App\Http\Controllers\Web\MessengerAuthController;
use App\Http\Controllers\Web\ProfileController;
use App\Http\Controllers\Web\MirrorController;
use App\Http\Controllers\Web\SeoController;
use App\Http\Controllers\Web\SiteController;
use Illuminate\Cookie\Middleware\AddQueuedCookiesToResponse;
use Illuminate\Foundation\Http\Middleware\VerifyCsrfToken;
use Illuminate\Session\Middleware\StartSession;
use Illuminate\Support\Facades\Route;
use Illuminate\View\Middleware\ShareErrorsFromSession;

// Public pages are anonymous and cacheable: no session, no cookies, no CSRF. Registered twice (fa at the root, en under /en).
Route::withoutMiddleware([StartSession::class, ShareErrorsFromSession::class, VerifyCsrfToken::class, AddQueuedCookiesToResponse::class])->group(function (): void {
    foreach (['fa' => '', 'en' => '/en'] as $lang => $prefix) {
        Route::get($prefix === '' ? '/' : $prefix.'/', [SiteController::class, 'landing'])->defaults('lang', $lang)->name("landing.$lang");
        Route::get($prefix.'/download', [SiteController::class, 'download'])->defaults('lang', $lang)->name("download.$lang");
    }
    Route::get('avatars/preset/{id}', [AvatarController::class, 'preset'])->where('id', 'a\d\d');
    Route::get('avatars/{user}', [AvatarController::class, 'user'])->whereNumber('user');
    Route::get('dl/{asset}/{name}', [MirrorController::class, 'show'])->whereNumber('asset');
    Route::get('robots.txt', [SeoController::class, 'robots']);
    Route::get('sitemap.xml', [SeoController::class, 'sitemap']);
    Route::get('llms.txt', [SeoController::class, 'llms']);
});

Route::middleware(['auth', 'verified', 'not.banned'])->group(function (): void {
    Route::get('device', [DeviceApprovalController::class, 'show'])->name('device');
    Route::post('device', [DeviceApprovalController::class, 'decide'])->middleware('throttle:device');
});

// Kelid puzzle challenge for the web element (admin switches it on per action).
Route::get('kelid/challenge', [KelidController::class, 'challenge'])->middleware('throttle:60,1');

// Sign-in, sign-up, verification and reset. Sensitive POSTs are throttled in the controller as well.
Route::middleware('guest')->group(function (): void {
    Route::get('login', [AuthController::class, 'showLogin'])->name('login');
    Route::post('login', [AuthController::class, 'login']);
    Route::get('register', [AuthController::class, 'showRegister']);
    Route::post('register', [AuthController::class, 'register'])->middleware(['throttle:10,60', 'captcha:signup']);
    Route::get('forgot-password', [AuthController::class, 'showForgot'])->name('password.request');
    Route::post('forgot-password', [AuthController::class, 'sendReset'])->middleware(['throttle:5,10', 'captcha:reset']);
    Route::get('reset-password/{token}', [AuthController::class, 'showReset'])->name('password.reset');
    Route::post('reset-password', [AuthController::class, 'reset'])->middleware('throttle:10,10');
    Route::get('auth/google', [AuthController::class, 'google']);
    Route::get('auth/google/callback', [AuthController::class, 'googleCallback']);
});
// Telegram (OpenID Connect redirect) and Bale (bot flow). Guests sign in, signed-in users link; the controller tells them apart.
Route::post('auth/telegram', [MessengerAuthController::class, 'telegramStart'])->middleware('throttle:messenger-start');
Route::get('auth/telegram/callback', [MessengerAuthController::class, 'telegramCallback'])->middleware('throttle:messenger-start');
Route::middleware('guest')->group(function (): void {
    Route::get('auth/telegram/confirm', [MessengerAuthController::class, 'telegramConfirmShow']);
    Route::post('auth/telegram/confirm', [MessengerAuthController::class, 'telegramConfirm'])->middleware('throttle:messenger-start');
});
Route::post('auth/bale/start', [MessengerAuthController::class, 'baleStart'])->middleware('throttle:messenger-start');
Route::get('auth/bale', [MessengerAuthController::class, 'baleWait']);
Route::get('auth/bale/status', [MessengerAuthController::class, 'baleStatus'])->middleware('throttle:messenger-poll');
Route::post('auth/bale/complete', [MessengerAuthController::class, 'baleComplete'])->middleware('throttle:messenger-start');
Route::post('auth/bale/cancel', [MessengerAuthController::class, 'baleCancel']);
Route::post('logout', [AuthController::class, 'logout'])->middleware('auth');
Route::middleware('auth')->group(function (): void {
    Route::get('email/verify', [AuthController::class, 'verifyNotice'])->name('verification.notice');
    Route::get('email/verify/{id}/{hash}', [AuthController::class, 'verify'])->middleware(['signed', 'throttle:6,1'])->name('verification.verify');
    Route::post('email/verification-notification', [AuthController::class, 'resend'])->middleware(['throttle:3,10', 'captcha:verify_resend']);
});
Route::middleware(['auth', 'not.banned'])->prefix('account')->group(function (): void {
    Route::get('/', [AccountController::class, 'show']);
    Route::get('profile', [ProfileController::class, 'show']);
    Route::get('profile/username-check', [ProfileController::class, 'check'])->middleware('throttle:username-check');
    Route::post('profile/username', [ProfileController::class, 'setUsername'])->middleware('throttle:10,10');
    Route::post('profile/avatar/preset', [ProfileController::class, 'setPreset'])->middleware('throttle:30,10');
    Route::post('profile/avatar/upload', [ProfileController::class, 'upload'])->middleware('throttle:avatar-upload');
    Route::post('profile/avatar/reset', [ProfileController::class, 'reset'])->middleware('throttle:30,10');
    Route::get('profile/avatar/preview', [ProfileController::class, 'preview']);
    Route::get('export', [AccountController::class, 'export'])->middleware('throttle:3,60');
    Route::post('identities/{provider}/unlink', [MessengerAuthController::class, 'unlink'])->middleware('throttle:10,10');
    Route::post('devices/{device}/revoke', [AccountController::class, 'revoke'])->whereNumber('device');
    Route::post('delete', [AccountController::class, 'destroy'])->middleware('throttle:3,60');
});

// Admin. AdminGate: staff only, admins also need TOTP. Sensitive writes also need a recent password.
Route::middleware(['auth', 'not.banned'])->prefix('admin')->name('admin.')->group(function (): void {
    Route::middleware('admin')->group(function (): void {
        Route::get('2fa/setup', [SecurityController::class, 'setup'])->name('2fa.setup');
        Route::post('2fa/setup', [SecurityController::class, 'confirmSetup'])->middleware('throttle:10,10')->name('2fa.setup.save');
        Route::get('2fa', [SecurityController::class, 'challenge'])->name('2fa.challenge');
        Route::post('2fa', [SecurityController::class, 'verify'])->middleware('throttle:10,10')->name('2fa.verify');
        Route::get('confirm', [SecurityController::class, 'confirmForm'])->name('confirm');
        Route::post('confirm', [SecurityController::class, 'confirm'])->middleware('throttle:10,10');

        Route::get('/', [AdminController::class, 'dashboard'])->name('dashboard');
        Route::middleware('role:moderator')->group(function (): void {
            Route::get('reports', [ModerationController::class, 'queue'])->name('reports');
            Route::post('moderation/act', [ModerationController::class, 'act']);
            Route::get('content', [ContentController::class, 'index'])->name('content');
            Route::get('content/{type}/{id}', [ContentController::class, 'show'])->whereNumber('id')->name('content.show');
            Route::post('content/bulk', [ContentController::class, 'bulk'])->name('content.bulk');
            Route::post('content/{type}/{id}/{action}', [ContentController::class, 'act'])->whereNumber('id')->where('action', 'hide|restore|dismiss');
            Route::post('reports/{report}', [AdminController::class, 'reportAct'])->whereNumber('report');
            Route::post('restore', [AdminController::class, 'restore']);
            Route::get('avatars', [AdminController::class, 'avatars'])->name('avatars');
            Route::get('avatars/{user}/image', [AdminController::class, 'avatarImage'])->whereNumber('user');
            Route::post('avatars/{user}', [AdminController::class, 'avatarAct'])->whereNumber('user');
        });
        Route::middleware('role:admin')->group(function (): void {
            Route::get('cms/{lang}', [AdminController::class, 'cms'])->name('cms');
            Route::get('cms/{lang}/preview', [AdminController::class, 'cmsPreview']);
            Route::post('cms/{lang}/save', [AdminController::class, 'cmsSave']);
            Route::post('cms/{lang}/discard', [AdminController::class, 'cmsDiscard']);
            Route::post('cms/{lang}/publish', [AdminController::class, 'cmsPublish'])->middleware('admin.recent');
            Route::get('settings', [AdminController::class, 'settings'])->name('settings');
            Route::post('settings', [AdminController::class, 'settingsSave'])->middleware('admin.recent');
            Route::get('releases', [AdminController::class, 'releases'])->name('releases');
            Route::post('releases/sync', [AdminController::class, 'releasesSync'])->middleware('throttle:6,10');
            Route::post('releases/{release}/flag', [AdminController::class, 'releaseFlag'])->middleware('admin.recent')->whereNumber('release');
            Route::post('assets/{asset}/flag', [AdminController::class, 'assetFlag'])->middleware('admin.recent')->whereNumber('asset');
            Route::get('users', [AdminController::class, 'users'])->name('users');
            Route::post('users/{user}/role', [AdminController::class, 'userRole'])->middleware('admin.recent')->whereNumber('user');
            Route::post('users/{user}/ban', [AdminController::class, 'userBan'])->middleware('admin.recent')->whereNumber('user');
            Route::get('audit', [AdminController::class, 'audit'])->name('audit');
            // Content moderation (admin only): permanent delete, bans from the queue, term lists, thresholds. Delete and bans need a recent password.
            Route::post('content/{type}/{id}/delete', [ContentController::class, 'act'])->defaults('action', 'delete')->whereNumber('id')->middleware('admin.recent');
            Route::post('content/bulk-delete', [ContentController::class, 'bulk'])->middleware('admin.recent')->name('content.bulk-delete');
            Route::post('moderation/delete', [ModerationController::class, 'delete'])->middleware('admin.recent');
            Route::post('moderation/ban', [ModerationController::class, 'ban'])->middleware('admin.recent');
            Route::get('moderation/terms', [ModerationController::class, 'terms'])->name('moderation.terms');
            Route::post('moderation/terms', [ModerationController::class, 'termSave'])->middleware('admin.recent');
            Route::post('moderation/terms/import', [ModerationController::class, 'termImport'])->middleware('admin.recent');
            Route::post('moderation/terms/{term}/delete', [ModerationController::class, 'termDelete'])->middleware('admin.recent')->whereNumber('term');
            Route::post('moderation/settings', [ModerationController::class, 'settings'])->middleware('admin.recent');
        });
    });
});

// Community: server-rendered public pages (fa at /community, en at /en/community) and the actions behind their buttons.
foreach (['fa' => '', 'en' => '/en'] as $lang => $prefix) {
    Route::get($prefix.'/community', [CommunityController::class, 'index'])->defaults('lang', $lang)->name("community.$lang");
    Route::get($prefix.'/community/leaderboard', [CommunityController::class, 'leaderboard'])->defaults('lang', $lang)->name("community.leaderboard.$lang");
    Route::get($prefix.'/community/video/{video}', [CommunityController::class, 'video'])->defaults('lang', $lang)->whereNumber('video');
    Route::get($prefix.'/community/revision/{revision}', [CommunityController::class, 'revision'])->defaults('lang', $lang)->whereNumber('revision');
    Route::get($prefix.'/community/playlist/{playlist}', [CommunityController::class, 'playlist'])->defaults('lang', $lang)->whereNumber('playlist');
    Route::get($prefix.'/community/u/{user}', [CommunityController::class, 'profile'])->defaults('lang', $lang)->where('user', '[0-9]+|[A-Za-z][A-Za-z0-9_.]{2,19}');
    Route::get($prefix.'/community/u/{user}/{direction}', [CommunityController::class, 'connections'])->defaults('lang', $lang)->where(['user' => '[0-9]+|[A-Za-z][A-Za-z0-9_.]{2,19}', 'direction' => 'followers|following']);
    Route::middleware(['auth', 'not.banned'])->group(function () use ($lang, $prefix): void {
        Route::get($prefix.'/community/saved', [CommunityController::class, 'saved'])->defaults('lang', $lang);
        Route::get($prefix.'/community/notifications', [CommunityController::class, 'notifications'])->defaults('lang', $lang);
        Route::get($prefix.'/community/revision/{revision}/fork', [CommunityActions::class, 'forkForm'])->defaults('lang', $lang)->whereNumber('revision');
    });
}
Route::get('community/avatar/{user}.svg', [CommunityActions::class, 'avatar'])->whereNumber('user')->middleware('throttle:read');
Route::get('community/revision/{revision}/download.{format}', [CommunityActions::class, 'download'])->whereNumber('revision')->where('format', 'vtt|srt')->middleware('throttle:read');
Route::post('community/report', [CommunityActions::class, 'report'])->middleware('throttle:community-report');
Route::middleware(['auth', 'not.banned'])->prefix('community')->group(function (): void {
    Route::middleware('throttle:social')->group(function (): void {
        Route::post('mark', [CommunityActions::class, 'mark']);
        Route::post('follow', [CommunityActions::class, 'follow']);
        Route::post('vote', [CommunityActions::class, 'vote']);
        Route::post('revision/{revision}/fork', [CommunityActions::class, 'fork'])->whereNumber('revision');
        Route::post('unshare', [CommunityActions::class, 'unshare']);
        Route::post('bio', [CommunityActions::class, 'saveBio']);
    });
    Route::middleware('throttle:community-comments')->group(function (): void {
        Route::post('comment', [CommunityActions::class, 'comment']);
        Route::post('comment/{comment}/edit', [CommunityActions::class, 'commentEdit'])->whereNumber('comment');
        Route::post('comment/{comment}/delete', [CommunityActions::class, 'commentDelete'])->whereNumber('comment');
    });
});
// Learning roadmaps (public pages, user builder, admin area): own file to keep the merge simple.
require __DIR__.'/roadmaps.php';
