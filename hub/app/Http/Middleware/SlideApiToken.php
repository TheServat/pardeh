<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Carbon;
use Laravel\Sanctum\PersonalAccessToken;
use Symfony\Component\HttpFoundation\Response;

/**
 * Sliding lifetime for device tokens without any client change: Sanctum expires a token `expiration` minutes after
 * `created_at`, so a token that is still in use gets `created_at` moved forward (at most once a day). A token that
 * is not used for the whole window expires; a stolen, unused token stops working. Runs after `auth:sanctum`.
 */
class SlideApiToken
{
    public function handle(Request $request, Closure $next): Response
    {
        $token = $request->user()?->currentAccessToken();
        if ($token instanceof PersonalAccessToken && $token->created_at instanceof Carbon && $token->created_at->lt(now()->subDay())) {
            // Conditional update: concurrent requests, or a revocation in between, never resurrect or double-write.
            PersonalAccessToken::query()->whereKey($token->getKey())->where('created_at', $token->created_at)->update(['created_at' => now()]);
        }

        return $next($request);
    }
}
