<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/** Sensitive admin actions need the password typed again within the last 10 minutes. */
class RecentPassword
{
    public function handle(Request $request, Closure $next): Response
    {
        if (time() - (int) $request->session()->get('admin_confirmed_at', 0) > 600) {
            if ($request->isMethodSafe()) {
                $request->session()->put('url.intended', $request->fullUrl());
            }

            return redirect()->route('admin.confirm');
        }

        return $next($request);
    }
}
