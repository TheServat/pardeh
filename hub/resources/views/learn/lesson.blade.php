@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}"><script defer src="/assets/learn.js?v={{ filemtime(public_path('assets/learn.js')) }}"></script>@endsection
@section('content')
@php
    $base = $p.'/learn/'.$r['slug']; $c = $r;
    $oly = 'oly://learn/lesson?'.http_build_query(array_filter(['roadmap' => $r['slug'], 'lesson' => $step['id'], 'youtube' => $step['youtube_id'], 'sub_en' => $step['subtitles']['en']['revision_id'] ?? null, 'sub_fa' => $step['subtitles']['fa']['revision_id'] ?? null]));
@endphp
<article class="learn lesson" data-lang="{{ $lang }}" data-base="{{ $p }}" data-roadmap="{{ $r['id'] }}">
  <nav class="crumbs" aria-label="{{ __('learn.breadcrumb') }}"><a href="{{ $p }}/learn">{{ __('learn.title') }}</a><span aria-hidden="true">/</span><a href="{{ $base }}">{{ $r['title'] }}</a><span aria-hidden="true">/</span><span>{{ $step['section_title'] }}</span></nav>
  <div class="lesson-grid">
    <div class="player-col">
      <div class="player"><iframe src="https://www.youtube-nocookie.com/embed/{{ $step['youtube_id'] }}?rel=0" title="{{ $step['title'] }}" loading="lazy" allow="accelerometer; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>
      <h1>{{ $step['title'] }}</h1>
      <p class="muted">{{ __('learn.lesson_of', ['i' => \App\Domain\Roadmaps\Fmt::digits((string) ($index + 1), $lang), 'n' => \App\Domain\Roadmaps\Fmt::digits((string) $total, $lang)]) }}@if ($step['duration_s']) · {{ \App\Domain\Roadmaps\Fmt::duration($step['duration_s'], $lang) }}@endif @if ($step['channel']) · {{ $step['channel'] }}@endif</p>
      <div class="actions">
        <button type="button" class="btn small done-btn" data-step="{{ $step['id'] }}" aria-pressed="false" hidden>{{ __('learn.mark_done') }}</button>
        <a class="btn small ghost" rel="nofollow" href="{{ $oly }}" data-oly>{{ __('learn.open_oly') }}</a>
        <a class="btn small ghost" href="{{ $p }}/download">{{ __('learn.get_oly') }}</a>
        <a class="btn small ghost" href="https://www.youtube.com/watch?v={{ $step['youtube_id'] }}" rel="noopener nofollow" target="_blank">{{ __('learn.open_youtube') }}</a>
      </div>
      <div class="dl-subs"><h2>{{ __('learn.subtitles') }}</h2>
        @php $any = (bool) ($step['subtitles']['en'] ?? $step['subtitles']['fa'] ?? null); @endphp
        @foreach (['en' => 'English', 'fa' => 'فارسی'] as $l => $name)
          @if ($step['subtitles'][$l])
            <div class="sub-row"><span>{{ $name }}</span>
              <a class="chip" href="{{ $base }}/lesson/{{ $step['id'] }}/{{ $l }}.vtt" download>.vtt</a><a class="chip" href="{{ $base }}/lesson/{{ $step['id'] }}/{{ $l }}.srt" download>.srt</a></div>
          @endif
        @endforeach
        @unless ($any)<p class="muted">{{ __('learn.no_subtitles') }}</p>@endunless
      </div>
      @if ($step['notes_html'])<section class="prose" dir="auto"><h2>{{ __('learn.notes') }}</h2>{!! $step['notes_html'] !!}</section>@endif
      @if ($step['practice_html'])<section class="prose practice" dir="auto"><h2>{{ __('learn.practice') }}</h2>{!! $step['practice_html'] !!}</section>@endif
      @if ($step['links'])<section class="reslinks"><h2>{{ __('learn.resources') }}</h2><ul>@foreach ($step['links'] as $l)<li><a href="{{ $l['url'] }}" rel="nofollow ugc noopener" target="_blank">{{ $l['label'] }}</a></li>@endforeach</ul></section>@endif
      <nav class="lesson-nav" aria-label="{{ __('learn.lesson_nav') }}">
        @if ($prev)<a href="{{ $base }}/lesson/{{ $prev['id'] }}" rel="prev">{{ __('learn.prev_lesson') }}: {{ \Illuminate\Support\Str::limit($prev['title'], 40) }}</a>@endif
        @if ($next)<a class="next" href="{{ $base }}/lesson/{{ $next['id'] }}" rel="next">{{ __('learn.next_lesson') }}: {{ \Illuminate\Support\Str::limit($next['title'], 40) }}</a>@endif
      </nav>
    </div>
    <aside class="outline" aria-label="{{ __('learn.path') }}">
      <a class="back" href="{{ $base }}">{{ $r['title'] }}</a>
      <div class="progress-line" hidden><div class="bar"><i></i></div><span class="pct"></span></div>
      @foreach ($r['sections'] as $sec)<h3>{{ $sec['title'] }}</h3><ol>@foreach ($sec['steps'] as $st)<li @if ($st['id'] === $step['id']) aria-current="step" @endif data-step="{{ $st['id'] }}"><a href="{{ $base }}/lesson/{{ $st['id'] }}">{{ $st['title'] }}</a></li>@endforeach</ol>@endforeach
    </aside>
  </div>
  <section class="discuss">@include('learn.partials.comments', ['subject' => $r['social']])</section>
</article>
@endsection
