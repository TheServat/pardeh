@php
    use App\Domain\Site\Seo;
    $p = $lang === 'en' ? '/en' : '';
    $other = $lang === 'en' ? 'fa' : 'en';
    $home = Seo::url($lang, '/');
    $canonical = Seo::url($lang, $meta['path']);
    $repo = \App\Domain\Site\Settings::get('site.repo_url');
    $alts = Seo::alternates($meta['path']);
    $css = '/assets/site.css?v='.filemtime(public_path('assets/site.css'));
    $js = '/assets/site.js?v='.filemtime(public_path('assets/site.js'));
    $gaId = config('services.google_analytics.id');
    $navIds = [$p.'/#features', $p.'/#how', $p.'/#screens', $p.'/download', $p.'/#faq'];
@endphp
<!doctype html>
<html lang="{{ $lang }}" dir="{{ $s['dir'] }}"@if ($gaId) data-ga="{{ $gaId }}"@endif>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{{ $meta['title'] }}</title>
<meta name="description" content="{{ $meta['description'] }}">
@if (! empty($meta['noindex']))<meta name="robots" content="noindex,follow">@endif
<link rel="canonical" href="{{ $canonical }}">
@foreach ($alts as $code => $href)<link rel="alternate" hreflang="{{ $code }}" href="{{ $href }}">
@endforeach
<meta name="theme-color" content="#0b0a0f">
<meta name="color-scheme" content="dark">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/brand/icon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/brand/icon-180.png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{{ \App\Domain\Site\Settings::get('site.name') }}">
<meta property="og:title" content="{{ $meta['title'] }}">
<meta property="og:description" content="{{ $meta['description'] }}">
<meta property="og:url" content="{{ $canonical }}">
<meta property="og:image" content="{{ Seo::base() }}/brand/cover.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:locale" content="{{ $lang === 'fa' ? 'fa_IR' : 'en_US' }}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{{ $meta['title'] }}">
<meta name="twitter:description" content="{{ $meta['description'] }}">
<meta name="twitter:image" content="{{ Seo::base() }}/brand/cover.png">
<link rel="preload" href="/assets/vazirmatn-{{ $lang === 'fa' ? 'arabic' : 'latin' }}-800.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{{ $css }}">
@foreach ($meta['jsonld'] ?? [] as $ld)<script type="application/ld+json">{!! Seo::json($ld) !!}</script>
@endforeach
@yield('head')
<script type="module" src="{{ $js }}"></script>
<script type="module" src="/assets/consent.js?v={{ filemtime(public_path('assets/consent.js')) }}"></script>
</head>
<body>
<a class="skip" href="#main">{{ $s['skip'] }}</a>
<header class="top" id="top">
  <a class="brand" href="{{ $home }}" aria-label="Pisheyar"><img src="/favicon.svg" alt="" width="34" height="34"><span dir="ltr">Pisheyar</span></a>
  <nav class="links" aria-label="Pisheyar">
    @foreach ($s['nav'] as $i => $label)<a href="{{ $navIds[$i] }}">{{ $label }}</a>@endforeach
    <a href="{{ $p }}/community" @if (str_starts_with($meta['path'], '/community')) aria-current="page" @endif>{{ $lang === 'en' ? 'Community' : 'جامعه' }}</a>
    <a href="{{ $p }}/learn">{{ $lang === 'fa' ? 'یادگیری' : 'Learn' }}</a>
  </nav>
  <div class="tools">
    <a class="ghost-btn" href="{{ $repo }}" rel="noopener" aria-label="GitHub">{!! \App\View\Icons::svg('github', 20) !!}</a>
    <a class="ghost-btn lang" href="{{ Seo::url($other, $meta['path']) }}" hreflang="{{ $other }}" lang="{{ $other }}">{!! \App\View\Icons::svg('globe', 18) !!}<span>{{ $s['otherLabel'] }}</span></a>
    <a class="btn small" href="{{ $p }}/download">{{ $s['ctaDownload'] }}</a>
  </div>
</header>
<main id="main">
@yield('content')
</main>
<footer class="foot">
  <a class="brand" href="{{ $home }}"><img src="/favicon.svg" alt="" width="26" height="26" loading="lazy"><span dir="ltr">Pisheyar</span></a>
  <nav aria-label="Pisheyar">
    <a href="{{ $repo }}" rel="noopener">GitHub</a><a href="{{ $p }}/download">{{ $s['nav'][3] }}</a>
    <a href="{{ Seo::url($other, $meta['path']) }}" hreflang="{{ $other }}" lang="{{ $other }}">{{ $s['otherLabel'] }}</a>
    @if ($email = \App\Domain\Site\Settings::get('site.contact_email'))<a href="mailto:{{ $email }}">{{ $email }}</a>@endif
  </nav>
  <p>{{ $s['footer'] }} <button type="button" class="linkish" data-consent-open>{{ __('hub.consent.settings', [], $lang) }}</button></p>
</footer>
<div class="consent" id="consent" role="region" aria-label="{{ __('hub.consent.settings', [], $lang) }}" hidden>
  <p>{{ __('hub.consent.text', [], $lang) }}</p>
  <div class="consent-act">
    <button type="button" class="btn small" data-consent="accept">{{ __('hub.consent.accept', [], $lang) }}</button>
    <button type="button" class="btn small ghost" data-consent="reject">{{ __('hub.consent.reject', [], $lang) }}</button>
  </div>
</div>
<script type="application/json" id="i18n">{!! Seo::json(['version' => $s['dlVersion'], 'for' => $s['forOs'], 'labels' => ['windows' => $s['dlWindows'], 'mac-arm' => $s['dlMacArm'], 'mac-intel' => $s['dlMacIntel'], 'linux' => $s['dlLinux'], 'android' => $lang === 'fa' ? 'اندروید' : 'Android']]) !!}</script>
</body>
</html>
