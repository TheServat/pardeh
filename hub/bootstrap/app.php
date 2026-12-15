<?php

use App\Http\Middleware\AdminGate;
use App\Http\Middleware\CacheHeaders;
use App\Http\Middleware\DecodeGzipBody;
use App\Http\Middleware\FallbackHostGuard;
use App\Http\Middleware\ForceHttps;
use App\Http\Middleware\GzipResponse;
use App\Http\Middleware\Idempotent;
use App\Http\Middleware\NotBanned;
use App\Http\Middleware\RecentPassword;
use App\Http\Middleware\RequireCaptcha;
use App\Http\Middleware\RequireRole;
use App\Http\Middleware\RequireUsername;
use App\Http\Middleware\ResolveClientIp;
use App\Http\Middleware\SetLocale;
use App\Http\Middleware\SlideApiToken;
use App\Support\Problem;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;
use Illuminate\Http\Request;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        web: __DIR__.'/../routes/web.php',
        api: __DIR__.'/../routes/api.php',
        commands: __DIR__.'/../routes/console.php',
        health: '/up',
    )
    ->withMiddleware(function (Middleware $middleware): void {
        // The peer address is checked against Cloudflare's ranges before any forwarded header is believed.
        // The direct fallback host serves the API and /up only; checked before anything can redirect or render.
        $middleware->prepend(FallbackHostGuard::class);
        $middleware->prepend(ResolveClientIp::class);
        $middleware->append(ForceHttps::class);
        $middleware->web(append: [SetLocale::class, RequireUsername::class, CacheHeaders::class]);
        $middleware->api(append: [CacheHeaders::class]);
        $middleware->alias(['role' => RequireRole::class, 'not.banned' => NotBanned::class, 'idempotent' => Idempotent::class, 'gzip.in' => DecodeGzipBody::class, 'gzip.out' => GzipResponse::class, 'captcha' => RequireCaptcha::class, 'admin' => AdminGate::class, 'admin.recent' => RecentPassword::class, 'token.slide' => SlideApiToken::class, 'username.set' => RequireUsername::class]);
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        $exceptions->shouldRenderJsonWhen(fn (Request $r) => $r->is('api/*') || $r->expectsJson());
        $exceptions->render(fn (Throwable $e, Request $r) => $r->is('api/*') || $r->expectsJson() ? Problem::fromThrowable($e) : null);
    })->create();
