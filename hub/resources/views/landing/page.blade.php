@extends('layouts.site')
@php
    $shots = ['library', 'watch', 'vocabulary', 'stats', 'settings'];
@endphp
@section('content')
  <section class="hero" aria-labelledby="hero-title">
    <div class="aura" aria-hidden="true"><i class="a1"></i><i class="a2"></i><i class="a3"></i></div>
    <div class="hero-copy">
      <p class="eyebrow reveal">{{ $s['eyebrow'] }}</p>
      <h1 id="hero-title" class="reveal" data-d="80"><span>{{ $s['h1a'] }}</span> <span class="grad">{{ $s['h1b'] }}</span></h1>
      <p class="lead reveal" data-d="160">{{ $s['lead'] }}</p>
      <div class="cta reveal" data-d="240">
        <a class="btn magnetic" href="{{ $p }}/download" data-primary-dl>{!! \App\View\Icons::svg('download', 20) !!}<span>{{ $s['ctaDownload'] }}</span><span class="os-hint" data-os-hint></span></a>
        <a class="btn ghost" href="{{ $repo }}" rel="noopener">{!! \App\View\Icons::svg('github', 20) !!}<span>{{ $s['ctaSource'] }}</span></a>
      </div>
    </div>
    <div class="stage reveal" data-d="200" data-tilt>
      <div class="device">
        <div class="bar" aria-hidden="true"><i></i><i></i><i></i><span dir="ltr">Pisheyar — watch</span></div>
        <img src="/shots/watch.webp" width="1440" height="900" alt="Pisheyar: {{ $s['shots'][1] }}" fetchpriority="high" decoding="async">
      </div>
      <div class="float f1" aria-hidden="true" dir="rtl">{{ $s['subFa'] }}</div>
      <div class="float f2" aria-hidden="true" dir="ltr">{{ $s['subEn'] }}</div>
    </div>
  </section>

  <section id="features" class="sec">
    <header class="sec-head reveal"><h2>{{ $s['featuresTitle'] }}</h2><p>{{ $s['featuresLead'] }}</p></header>
    <div class="grid">
      @foreach ($s['features'] as $k => [$ic, $t, $d])
        <article class="card reveal" data-d="{{ $k * 70 }}"><span class="ic">{!! \App\View\Icons::svg($ic) !!}</span><h3>{{ $t }}</h3><p>{{ $d }}</p></article>
      @endforeach
    </div>
  </section>

  <section id="community" class="sec">
    <header class="sec-head reveal"><h2>{{ $s['hubTitle'] }}</h2><p>{{ $s['hubLead'] }}</p></header>
    <div class="grid hub">
      @foreach ($s['hub'] as $k => [$ic, $t, $d])
        <article class="card reveal" data-d="{{ $k * 70 }}"><span class="ic">{!! \App\View\Icons::svg($ic) !!}</span><h3>{{ $t }}</h3><p>{{ $d }}</p></article>
      @endforeach
    </div>
    <p class="hub-links reveal">
      @foreach ([$p.'/community', $p.'/community/leaderboard', $p.'/learn', url('/login')] as $k => $href)
        <a class="btn small ghost" href="{{ $href }}">{{ $s['hubLinks'][$k] ?? '' }}</a>
      @endforeach
    </p>
  </section>

  <section id="how" class="sec">
    <header class="sec-head reveal"><h2>{{ $s['howTitle'] }}</h2></header>
    <ol class="steps">
      @foreach ($s['how'] as $k => [$t, $d])
        <li class="step reveal" data-d="{{ $k * 90 }}"><span class="num">{{ $k + 1 }}</span><h3>{{ $t }}</h3><p>{{ $d }}</p></li>
      @endforeach
    </ol>
  </section>

  <section id="screens" class="sec">
    <header class="sec-head reveal"><h2>{{ $s['shotsTitle'] }}</h2></header>
    <div class="tabs reveal" role="tablist" aria-label="{{ $s['shotsTitle'] }}">
      @foreach ($shots as $k => $n)
        <button type="button" role="tab" id="tab-{{ $n }}" aria-controls="shot-{{ $n }}" aria-selected="{{ $k === 1 ? 'true' : 'false' }}" tabindex="{{ $k === 1 ? 0 : -1 }}" data-shot="{{ $n }}">{{ $s['shots'][$k] }}</button>
      @endforeach
    </div>
    <div class="gallery reveal">
      @foreach ($shots as $k => $n)
        <figure class="pane" role="tabpanel" id="shot-{{ $n }}" aria-labelledby="tab-{{ $n }}" @if ($k !== 1) hidden @endif>
          <img src="/shots/{{ $n }}.webp" width="1440" height="900" loading="lazy" decoding="async" alt="{{ $s['shots'][$k] }} · Pisheyar">
        </figure>
      @endforeach
    </div>
  </section>

  <section id="mobile" class="sec mobile" aria-labelledby="mobile-title">
    <div class="mobile-copy">
      <h2 id="mobile-title" class="reveal">{{ $s['mobileTitle'] }}</h2>
      <p class="mobile-lead reveal" data-d="60">{{ $s['mobileLead'] }}</p>
      <ul class="ticks reveal" data-d="120">
        @foreach ($s['mobilePoints'] as $pt)<li>{{ $pt }}</li>@endforeach
      </ul>
      <div class="reveal" data-d="180">@include('partials.apk')</div>
    </div>
    <div class="phones reveal" data-d="140">
      <figure class="phone">
        <img src="/shots/phone-library.webp?v={{ filemtime(public_path('shots/phone-library.webp')) }}" width="540" height="1156" loading="lazy" decoding="async" alt="{{ $s['mobileShots'][0] ?? '' }}">
      </figure>
      <figure class="phone second">
        <img src="/shots/phone-community.webp?v={{ filemtime(public_path('shots/phone-community.webp')) }}" width="540" height="1156" loading="lazy" decoding="async" alt="{{ $s['mobileShots'][1] ?? '' }}">
      </figure>
    </div>
  </section>

  <section id="download" class="sec download">
    <header class="sec-head reveal"><h2>{{ $s['downloadTitle'] }}</h2><p>{{ $s['downloadLead'] }}</p></header>
    @include('partials.os-cards')
  </section>


  <section id="faq" class="sec narrow">
    <header class="sec-head reveal"><h2>{{ $s['faqTitle'] }}</h2></header>
    @foreach ($s['faq'] as [$q, $a])
      <details class="qa reveal"><summary>{{ $q }}{!! \App\View\Icons::svg('chev', 18) !!}</summary><p>{{ $a }}</p></details>
    @endforeach
  </section>

  <section class="closing">
    <img class="reveal" src="/favicon.svg" alt="" width="88" height="88" loading="lazy">
    <h2 class="reveal">{{ $s['closingTitle'] }}</h2>
    <p class="reveal">{{ $s['closingLead'] }}</p>
    <a class="btn magnetic reveal" href="{{ $p }}/download">{!! \App\View\Icons::svg('download', 20) !!}<span>{{ $s['ctaDownload'] }}</span></a>
  </section>
@endsection
