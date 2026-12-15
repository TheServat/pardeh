<?php

namespace App\Http\Middleware;

use App\Support\Problem;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\InputBag;
use Symfony\Component\HttpFoundation\Response;

/** Accepts `Content-Encoding: gzip` request bodies, with a hard cap on the inflated size (decompression bombs). */
class DecodeGzipBody
{
    private const MAX_INFLATED = 8 * 1024 * 1024;

    public function handle(Request $request, Closure $next): Response
    {
        if (strtolower((string) $request->header('Content-Encoding')) === 'gzip') {
            $body = @gzdecode($request->getContent(), self::MAX_INFLATED + 1);
            if ($body === false || strlen($body) > self::MAX_INFLATED) {
                return Problem::make(400, 'Bad gzip body', 'The body is not valid gzip or is larger than 8 MB when inflated.');
            }
            $request->headers->remove('Content-Encoding');
            $request->initialize($request->query->all(), [], $request->attributes->all(), $request->cookies->all(), $request->files->all(), $request->server->all(), $body);
            $request->headers->set('Content-Length', (string) strlen($body));
            // Global middleware (TrimStrings, ...) may already have parsed the compressed bytes as JSON; replace that cache.
            $decoded = json_decode($body, true);
            $request->setJson(new InputBag(is_array($decoded) ? $decoded : []));
        }

        return $next($request);
    }
}
