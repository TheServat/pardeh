@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}"><script defer src="/assets/learn.js?v={{ filemtime(public_path('assets/learn.js')) }}"></script>@endsection
@section('content')
@php $c = $r; @endphp
<article class="learn roadmap" data-lang="{{ $lang }}" data-base="{{ $p }}" data-roadmap="{{ $r['id'] }}">
  @if ($preview)<div class="flash" role="note">{{ __('learn.preview_note') }}</div>@endif
  <nav class="crumbs" aria-label="{{ __('learn.breadcrumb') }}"><a href="{{ $p }}/learn">{{ __('learn.title') }}</a>@foreach ($r['category_trail'] as $t)<span aria-hidden="true">/</span><a href="{{ $p }}/learn/c/{{ $t['slug'] }}">{{ $t['name'] }}</a>@endforeach</nav>
  <header class="rhero">
    <div class="rhero-cover">@if ($r['cover'])<img src="{{ $r['cover'] }}" alt="" width="640" height="360">@endif<span class="ring big" data-ring="{{ $r['id'] }}" hidden><svg viewBox="0 0 36 36" aria-hidden="true"><circle class="bg" cx="18" cy="18" r="15.9"/><circle class="fg" cx="18" cy="18" r="15.9"/></svg><b></b></span></div>
    <div class="rhero-body">
      <div class="row-top">@include('learn.partials.badge', ['c' => $c])<span class="lvl lvl-{{ $r['level'] }}">{{ __('learn.level_'.$r['level']) }}</span>@if ($r['featured'])<span class="star">★ {{ __('learn.featured') }}</span>@endif</div>
      <h1>{{ $r['title'] }}</h1>
      @if ($r['summary'])<p class="lead">{{ $r['summary'] }}</p>@endif
      @include('learn.partials.author', ['c' => $c])
      <ul class="stats">
        <li><b>{{ \App\Domain\Roadmaps\Fmt::digits((string) $r['steps'], $lang) }}</b> {{ __('learn.lessons') }}</li>
        @if ($r['hours'] !== null)<li><b>{{ \App\Domain\Roadmaps\Fmt::hours($r['hours'], $lang) }}</b></li>@endif
        <li class="learners"><b>{{ \App\Domain\Roadmaps\Fmt::count($r['learners'], $lang) }}</b> {{ __('learn.learning') }}</li>
      </ul>
      <div class="progress-line" hidden><div class="bar"><i></i></div><span class="pct"></span></div>
      <div class="actions">
        @php $first = $r['sections'][0]['steps'][0]['id'] ?? null; @endphp
        @if ($first && ! $preview)<a class="btn" href="{{ $p }}/learn/{{ $r['slug'] }}/lesson/{{ $first }}" data-start>{{ __('learn.start') }}</a>@endif
        @include('learn.partials.share', ['slug' => $r['slug'], 'text' => $r['title']])
      </div>
      @include('learn.partials.social', ['subject' => $r['social']])
    </div>
  </header>

  @if ($r['prerequisites'])
    <section class="prereq"><h2>{{ __('learn.prerequisites') }}</h2><ul>@foreach ($r['prerequisites'] as $pr)<li><a href="{{ $p }}/learn/{{ $pr['slug'] }}">{{ $pr['title'] }}</a> <small>{{ __('learn.level_'.$pr['level']) }}</small></li>@endforeach</ul></section>
  @endif
  @if ($r['description_html'])<section class="prose" dir="auto">{!! $r['description_html'] !!}</section>@endif

  @if (! $preview && $similar)
    <section class="similar" aria-labelledby="sim-h"><h2 id="sim-h">{{ __('learn.similar') }}</h2><div class="cards">@include('learn.partials.cards', ['cards' => $similar])</div></section>
  @endif

  <section class="path" aria-labelledby="path-h">
    <h2 id="path-h">{{ __('learn.path') }}</h2>
    @foreach ($r['sections'] as $si => $sec)
      <div class="sec-block">
        <h3><span class="num">{{ \App\Domain\Roadmaps\Fmt::digits((string) ($si + 1), $lang) }}</span> {{ $sec['title'] }}</h3>
        @if ($sec['description'])<p class="muted">{{ $sec['description'] }}</p>@endif
        <ol class="steps">
          @foreach ($sec['steps'] as $st)
            <li class="step" data-step="{{ $st['id'] }}">
              <button type="button" class="check" role="checkbox" aria-checked="false" data-step="{{ $st['id'] }}" aria-label="{{ __('learn.mark_done') }}" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></button>
              <a class="thumb" href="{{ $p }}/learn/{{ $r['slug'] }}/lesson/{{ $st['id'] }}" tabindex="-1" aria-hidden="true"><img src="{{ $st['thumbnail'] }}" alt="" loading="lazy" width="160" height="90">@if ($st['duration_s'])<span class="dur">{{ \App\Domain\Roadmaps\Fmt::duration($st['duration_s'], $lang) }}</span>@endif</a>
              <div class="info"><a class="t" href="{{ $p }}/learn/{{ $r['slug'] }}/lesson/{{ $st['id'] }}">{{ $st['title'] }}</a>
                <div class="subs">@foreach (['en', 'fa'] as $l)@if ($st['subtitles'][$l])<span class="chip tiny">{{ strtoupper($l) }} {{ __('learn.subtitle') }}</span>@endif @endforeach</div></div>
            </li>
          @endforeach
        </ol>
      </div>
    @endforeach
  </section>

  <section class="discuss">@include('learn.partials.comments', ['subject' => $r['social']])</section>
</article>
@endsection
