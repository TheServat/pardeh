<?php

namespace App\Http\Middleware;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Site\Settings;
use Closure;
use Illuminate\Http\Request;
use Laravel\Sanctum\PersonalAccessToken;
use Symfony\Component\HttpFoundation\Response;

/**
 * `captcha:<action>`: when the admin switched the captcha on for this action, the request must carry a valid token.
 * Only a request authenticated by a real Sanctum token on an API route (the apps) is exempt: apps use tokens and rate
 * limits instead. A bare `Authorization: Bearer x` header proves nothing, and web (session) routes are never exempt.
 * Fails closed when Kelid is down.
 */
class RequireCaptcha
{
    public function __construct(private readonly CaptchaVerifier $captcha) {}

    public function handle(Request $request, Closure $next, string $action): Response
    {
        if (! Settings::get("captcha.$action") || $this->isAuthenticatedApp($request)) {
            return $next($request);
        }
        if ($this->captcha->verify((string) $request->input('kelid_token', ''), $action, $request->ip())) {
            return $next($request);
        }
        if ($request->expectsJson()) {
            abort(422, 'Captcha required');
        }

        return back()->withInput($request->except(['password', 'password_confirmation']))->withErrors(['captcha' => __('hub.captcha_failed')]);
    }

    private function isAuthenticatedApp(Request $request): bool
    {
        if (! $request->is('api/*') || $request->bearerToken() === null) {
            return false;
        }

        // A session user resolved through the sanctum guard carries a TransientToken, not a stored token.
        return $request->user('sanctum')?->currentAccessToken() instanceof PersonalAccessToken;
    }
}
