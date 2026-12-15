<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\URL;
use Symfony\Component\HttpFoundation\Response;

/**
 * Direct fallback host(s) (HUB_API_FALLBACK_HOSTS, for example pisheyar.yaadestan.ir: no Cloudflare, so the apps still reach
 * the server when Cloudflare is blocked). They serve the apps' API (`api/*`) and the health check (`up`) only. The website,
 * admin, OAuth callbacks and email links are 404 there, never redirected, so the fallback cannot be used as a second
 * face of the site (phishing, cache or session confusion). Links generated while serving it point at APP_URL.
 * The Host header is compared against an exact allowlist; it never decides where a redirect goes.
 */
class FallbackHostGuard
{
    public static function isFallback(Request $request): bool
    {
        $hosts = array_map('strtolower', array_map('trim', (array) config('hub.api_fallback_hosts')));

        return $hosts !== [] && in_array(strtolower($request->getHost()), $hosts, true);
    }

    public function handle(Request $request, Closure $next): Response
    {
        if (! self::isFallback($request)) {
            return $next($request);
        }
        if (! $request->is('api/*', 'up')) {
            abort(404);
        }
        URL::forceRootUrl((string) config('app.url'));

        return $next($request);
    }
}
