<?php

namespace App\Support;

use App\Domain\Content\InvalidContent;
use App\Domain\Library\InvalidLibraryWrite;
use App\Domain\Library\LibraryQuotaExceeded;
use Illuminate\Auth\Access\AuthorizationException;
use Illuminate\Auth\AuthenticationException;
use Illuminate\Database\Eloquent\ModelNotFoundException;
use Illuminate\Http\Exceptions\ThrottleRequestsException;
use Illuminate\Http\JsonResponse;
use Illuminate\Validation\ValidationException;
use Symfony\Component\HttpKernel\Exception\HttpExceptionInterface;
use Throwable;

/** RFC 9457 problem+json responses. */
final class Problem
{
    /** @param  array<string, mixed>  $extra */
    public static function make(int $status, string $title, ?string $detail = null, array $extra = [], array $headers = []): JsonResponse
    {
        $body = ['type' => 'about:blank', 'title' => $title, 'status' => $status] + ($detail !== null ? ['detail' => $detail] : []) + $extra;
        $headers['Content-Type'] = 'application/problem+json';

        return new JsonResponse($body, $status, $headers);
    }

    public static function fromThrowable(Throwable $e): JsonResponse
    {
        return match (true) {
            $e instanceof InvalidContent => self::make(422, 'Invalid content', $e->getMessage()),
            $e instanceof LibraryQuotaExceeded => self::make(422, 'Quota exceeded', $e->getMessage(), ['error' => 'quota_exceeded']),
            $e instanceof InvalidLibraryWrite => self::make(422, 'Invalid write', $e->getMessage()),
            $e instanceof ValidationException => self::make(422, 'Validation failed', null, ['errors' => $e->errors()]),
            $e instanceof AuthenticationException => self::make(401, 'Unauthenticated', 'A valid bearer token is required.'),
            $e instanceof AuthorizationException => self::make(403, 'Forbidden', 'You are not allowed to do this.'),
            $e instanceof ModelNotFoundException => self::make(404, 'Not found'),
            $e instanceof ThrottleRequestsException => self::make(429, 'Too many requests', null, [], $e->getHeaders()),
            $e instanceof HttpExceptionInterface => self::make($e->getStatusCode(), $e->getMessage() !== '' ? $e->getMessage() : 'Error', null, [], $e->getHeaders()),
            default => self::make(500, 'Server error', config('app.debug') ? $e->getMessage() : null),
        };
    }
}
