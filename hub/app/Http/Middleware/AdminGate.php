<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Entry to the admin area for signed-in staff. Admins and moderators must also have set up and passed two-step verification in
 * this session; sensitive routes additionally need a recent password confirmation (`admin.recent`).
 */
class AdminGate
{
    public function handle(Request $request, Closure $next): Response
    {
        $user = $request->user();
        abort_unless($user !== null && $user->isModerator() && ! $user->isBanned(), 403, 'Forbidden');
        if (! $request->routeIs('admin.2fa.*')) {
            if ($user->totp_confirmed_at === null) {
                return redirect()->route('admin.2fa.setup');
            }
            if (! $request->session()->get('admin_2fa')) {
                return redirect()->route('admin.2fa.challenge');
            }
        }

        return $next($request);
    }
}
