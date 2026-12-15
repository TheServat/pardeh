@php
    $rtl = app()->getLocale() === 'fa';
    $user = auth()->user();
@endphp
<!doctype html>
<html lang="{{ app()->getLocale() }}" dir="{{ $rtl ? 'rtl' : 'ltr' }}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>@yield('title', 'Pisheyar')</title>
@php $desc = trim($__env->yieldContent('description')) ?: __('hub.seo.default'); @endphp
<meta name="description" content="{{ $desc }}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Pisheyar">
<meta property="og:title" content="@yield('title', 'Pisheyar')">
<meta property="og:description" content="{{ $desc }}">
<meta property="og:image" content="{{ \App\Domain\Site\Seo::base() }}/brand/cover.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="@yield('title', 'Pisheyar')">
<meta name="twitter:description" content="{{ $desc }}">
<meta name="twitter:image" content="{{ \App\Domain\Site\Seo::base() }}/brand/cover.png">
<meta name="theme-color" content="#0b0a0f">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/site.css?v={{ filemtime(public_path('assets/site.css')) }}">
<link rel="stylesheet" href="/assets/app.css?v={{ filemtime(public_path('assets/app.css')) }}">
@yield('head')
</head>
<body class="app">
<header class="top solid" id="top">
  <a class="brand" href="{{ $rtl ? '/' : '/en/' }}" aria-label="Pisheyar"><img src="/favicon.svg" alt="" width="34" height="34"><span dir="ltr">Pisheyar</span></a>
  <nav class="links" aria-label="Pisheyar">
    @if ($user?->isModerator())<a href="{{ url('/admin') }}">{{ __('hub.admin') }}</a>@endif
    @if ($user)<a href="{{ url('/account') }}">@if ($user->username)<img class="avatar sm" src="{{ \App\Domain\Profile\AvatarService::url($user) }}" alt="" width="22" height="22"> @endif{{ __('hub.account') }}</a>@endif
  </nav>
  <div class="tools">
    <a class="ghost-btn lang" href="{{ url()->current() }}?lang={{ $rtl ? 'en' : 'fa' }}">{{ $rtl ? 'English' : 'فارسی' }}</a>
    @if ($user)
      <form method="post" action="{{ url('/logout') }}" class="inline">@csrf<button class="ghost-btn" type="submit">{{ __('hub.logout') }}</button></form>
    @else
      <a class="btn small" href="{{ url('/login') }}">{{ __('hub.login') }}</a>
    @endif
  </div>
</header>
<main id="main" class="wrap @yield('wrapclass')">
@if (session('status'))<div class="flash" role="status">{{ __('hub.'.session('status')) }}</div>@endif
@if (session('error'))<div class="flash err" role="alert">{{ __('hub.'.session('error')) }}</div>@endif
@yield('content')
</main>
</body>
</html>
