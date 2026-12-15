<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class RequireRole
{
    public function handle(Request $request, Closure $next, string $role): Response
    {
        $user = $request->user();
        $ok = $user !== null && ($role === 'moderator' ? $user->isModerator() : $user->isAdmin());
        abort_unless($ok, 403, 'Forbidden');

        return $next($request);
    }
}
