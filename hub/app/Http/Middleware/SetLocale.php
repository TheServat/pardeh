<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class SetLocale
{
    public function handle(Request $request, Closure $next): Response
    {
        $lang = $request->query('lang', $request->cookie('hub_lang', 'fa'));
        app()->setLocale($lang === 'en' ? 'en' : 'fa');

        return $next($request);
    }
}
