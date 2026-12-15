<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class ForceHttps
{
    public function handle(Request $request, Closure $next): Response
    {
        $secure = app()->isProduction();
        if ($secure && ! $request->isSecure() && ! $request->is('up')) {
            // The target host comes from APP_URL, never from the Host header (no open redirect through a forged Host).
            // The one exception is a configured fallback host (exact allowlist), which stays on its own name.
            $host = FallbackHostGuard::isFallback($request) ? $request->getHost() : (parse_url((string) config('app.url'), PHP_URL_HOST) ?: $request->getHost());

            return redirect('https://'.$host.$request->getRequestUri(), 301);
        }
        $response = $next($request);
        if ($secure) {
            // Start short (1 day); raise to a year once HTTPS is confirmed everywhere. See docs/hub.md.
            $response->headers->set('Strict-Transport-Security', 'max-age='.config('hub.hsts_max_age', 86400));
        }
        $response->headers->set('X-Content-Type-Options', 'nosniff');
        $response->headers->set('Referrer-Policy', 'strict-origin-when-cross-origin');
        $response->headers->set('X-Frame-Options', 'DENY');
        // Strict CSP: scripts, styles and fonts only from this origin, no inline code. Blob workers are for the Kelid captcha.
        // Google Analytics hosts are allowed only for the consent-gated gtag loader (public pages; nothing loads before Accept).
        $response->headers->set('Content-Security-Policy', "default-src 'self'; script-src 'self' https://*.googletagmanager.com; style-src 'self'; img-src 'self' data: https://*.google-analytics.com https://*.googletagmanager.com; font-src 'self'; connect-src 'self' https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'");

        return $response;
    }
}
