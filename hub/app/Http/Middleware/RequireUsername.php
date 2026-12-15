<?php

namespace App\Http\Middleware;

use App\Support\Problem;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Every signed-in account must have chosen a username. Web: sent to the picker (the page they wanted is remembered and
 * they land back on it, for example the /device approval step). API: 403 problem+json with `error: username_required`
 * and `profile_url`; `/api/v1/me*` stays open so an app can read its profile and set the name with `PUT /me/username`.
 */
class RequireUsername
{
    /** Paths a signed-in account without a username may still use. */
    private const OPEN = ['account/profile*', 'account/delete', 'account/export', 'logout', 'avatars/*', 'kelid/*', 'up', 'api/v1/me*', 'api/v1/device*'];

    public function handle(Request $request, Closure $next): Response
    {
        $user = $request->user();
        if ($user === null || $user->username !== null || $request->is(...self::OPEN)) {
            return $next($request);
        }
        if ($request->is('api/*') || $request->expectsJson()) {
            return Problem::make(403, 'Username required', 'Choose a username first: PUT /api/v1/me/username, or open the profile page in a browser.',
                ['error' => 'username_required', 'profile_url' => url('/account/profile')]);
        }
        if ($request->isMethod('GET')) {
            $request->session()->put('url.intended', $request->fullUrl());
        }

        return redirect('/account/profile');
    }
}
