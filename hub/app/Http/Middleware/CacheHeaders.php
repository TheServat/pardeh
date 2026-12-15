<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Cache-Control policy. Anything tied to a user (session, bearer token, admin, sync, device flows) is
 * `private, no-store`, so Cloudflare never stores a page that contains user data. Anonymous GET pages that
 * route middleware marked with `cache.public` get a short public cache plus an ETag.
 */
class CacheHeaders
{
    private const PRIVATE_PREFIXES = ['admin*', 'api/v1/sync*', 'api/v1/device*', 'api/v1/me*', 'login', 'register', 'auth/*', 'device*', 'account*', 'forgot-password', 'reset-password*', 'verify-email*', 'logout'];

    public function handle(Request $request, Closure $next, string $public = ''): Response
    {
        /** @var Response $response */
        $response = $next($request);
        if ($response->headers->has('Cache-Control') && ! str_contains((string) $response->headers->get('Cache-Control'), 'no-cache')) {
            return $response;
        }
        $personal = $response->headers->getCookies() !== [] || $request->user() !== null || $request->hasCookie(config('session.cookie')) || $request->bearerToken() !== null
            || $request->is(...self::PRIVATE_PREFIXES) || ! $request->isMethodCacheable();
        if ($personal || $response->getStatusCode() >= 300) {
            $response->headers->set('Cache-Control', 'private, no-store');
            $response->headers->set('Vary', 'Cookie, Authorization');

            return $response;
        }
        if ($request->is('api/*', 'search*')) {
            $response->headers->set('Cache-Control', 'public, max-age=30, s-maxage=30');
        } else {
            $response->headers->set('Cache-Control', 'public, max-age=60, s-maxage=300');
        }
        $response->setEtag(md5((string) $response->getContent()));
        $response->isNotModified($request);

        return $response;
    }
}
