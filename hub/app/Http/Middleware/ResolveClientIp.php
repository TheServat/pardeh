<?php

namespace App\Http\Middleware;

use App\Support\Cidr;
use App\Support\CloudflareRanges;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Establishes the real visitor address (used by every rate limit, login throttle, audit entry and vote check).
 *
 * - Peer inside Cloudflare's published ranges: CF-Connecting-IP is believed.
 * - Peer inside HUB_TRUSTED_PROXIES (the reverse proxy in front of the app, for example Caddy): X-Forwarded-For is
 *   walked right to left, skipping trusted proxies; the first other address is the client. When that hop is a Cloudflare
 *   edge (Caddy does not trust Cloudflare, so it records the edge as the peer), the request really came through
 *   Cloudflare, which overwrites CF-Connecting-IP: that header is believed, if it is a valid address. CF-Connecting-IP
 *   from a request whose hop is not a Cloudflare address is ignored.
 * - On a direct fallback host (HUB_API_FALLBACK_HOSTS) Cloudflare is never assumed: only the trusted proxy's
 *   X-Forwarded-For counts and CF-Connecting-IP is ignored.
 * - Any other peer: forwarded headers are ignored and the peer address is used, so they cannot be spoofed.
 */
class ResolveClientIp
{
    public function handle(Request $request, Closure $next): Response
    {
        $peer = (string) $request->server->get('REMOTE_ADDR', '');
        // The direct fallback host has no Cloudflare in front: CF-Connecting-IP there is whatever the client typed.
        $cf = config('hub.cloudflare.enabled') && ! FallbackHostGuard::isFallback($request) ? CloudflareRanges::all() : [];
        $proxies = array_map('trim', (array) config('hub.trusted_proxies'));
        $ip = null;
        $viaProxy = false;

        if ($peer !== '' && Cidr::contains($cf, $peer)) {
            $candidate = (string) $request->headers->get('CF-Connecting-IP', '');
            $ip = filter_var($candidate, FILTER_VALIDATE_IP) !== false ? $candidate : null;
            $viaProxy = true;
        } elseif ($peer !== '' && $proxies !== [] && Cidr::contains($proxies, $peer)) {
            $hops = array_reverse(array_map('trim', explode(',', (string) $request->headers->get('X-Forwarded-For', ''))));
            foreach ($hops as $hop) {
                if (filter_var($hop, FILTER_VALIDATE_IP) === false) {
                    break;
                }
                $ip = $hop;
                if (Cidr::contains($proxies, $hop)) {
                    continue;
                }
                if (Cidr::contains($cf, $hop)) {
                    $client = filter_var((string) $request->headers->get('CF-Connecting-IP', ''), FILTER_VALIDATE_IP);
                    if ($client !== false) {
                        $ip = $client;
                        break;
                    }

                    continue;   // no usable header: keep walking left
                }
                break;
            }
            $viaProxy = true;
        }
        if ($ip !== null) {
            $request->server->set('REMOTE_ADDR', $ip);
        }
        if ($viaProxy && strtolower((string) $request->headers->get('X-Forwarded-Proto')) === 'https') {
            $request->server->set('HTTPS', 'on');
        }

        return $next($request);
    }
}
