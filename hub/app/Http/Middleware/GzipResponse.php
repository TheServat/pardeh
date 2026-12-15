<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/** gzip for large JSON responses when the client accepts it (sync pulls can be big). */
class GzipResponse
{
    public function handle(Request $request, Closure $next): Response
    {
        $response = $next($request);
        $body = (string) $response->getContent();
        if (str_contains((string) $request->header('Accept-Encoding'), 'gzip') && strlen($body) > 1024 && ! $response->headers->has('Content-Encoding') && $response->getStatusCode() === 200) {
            $response->setContent((string) gzencode($body, 5));
            $response->headers->set('Content-Encoding', 'gzip');
            $response->headers->set('Vary', 'Accept-Encoding, Cookie, Authorization');
            $response->headers->remove('Content-Length');
        }

        return $response;
    }
}
