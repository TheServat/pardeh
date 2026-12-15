@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
<section class="sec community">
  @include('community._head')
  <div class="detail-grid">
    <div>@include('community._card', ['item' => $c])
      <p class="muted small"><a href="{{ $p }}/community/video/{{ $c['video_id'] }}">{{ __('community.video') }}</a>@if ($parent) · {{ __('community.forked_from') }} <a href="{{ $p }}/community/revision/{{ $parent->id }}">#{{ $parent->id }}@if ($parent->author) ({{ $parent->author }})@endif</a>@endif</p>
      <x-social.report type="revision" :id="$c['id']" :viewer="$viewer" />
    </div>
    <aside class="panel">
      <h2>{{ __('community.use_title') }}</h2>
      @if ($c['kind'] === 1)<p class="row"><a class="btn small" href="{{ url('/community/revision/'.$c['id'].'/download.vtt') }}">{{ __('community.download_vtt') }}</a><a class="btn ghost small" href="{{ url('/community/revision/'.$c['id'].'/download.srt') }}">{{ __('community.download_srt') }}</a></p>@endif
      <details open><summary><b>{{ __('community.open_in_oly') }}</b></summary><p class="muted">{{ __('community.oly_steps', ['author' => $c['author']['name'] ?? 'Pisheyar', 'lang' => $c['language']]) }}</p>@if ($youtube)<p><a class="btn ghost small" href="{{ $youtube }}" rel="noopener nofollow" target="_blank">{{ __('community.open_youtube') }}</a></p>@endif</details>
      @if ($viewer && $c['kind'] === 1)<p><a class="btn ghost small" href="{{ $p }}/community/revision/{{ $c['id'] }}/fork">{{ __('community.fork') }}</a></p>@endif
      @if ($viewer && ($c['author']['id'] ?? 0) !== $viewer->id)
        <form method="post" action="{{ url('/community/vote') }}" class="stack">@csrf<input type="hidden" name="revision" value="{{ $c['id'] }}">
          <fieldset><legend>{{ __('community.rate') }}</legend><p class="muted small">{{ __('community.rate_hint') }}</p>
            <div class="row">@foreach ([1, 2, 3, 4, 5] as $s)<label class="check"><input type="radio" name="stars" value="{{ $s }}" required @checked((int) $myVote === $s)> {{ $s }}★</label>@endforeach</div></fieldset>
          <button class="btn small" type="submit">{{ __('community.rate_go') }}</button></form>
      @endif
    </aside>
  </div>
  <h2>{{ __('community.preview') }} @if ($cues)<span class="muted small">({{ __('community.cues_n', ['n' => $cues['total']]) }})</span>@endif</h2>
  @if ($cues)<ol class="cue-list">@foreach ($cues['rows'] as [$start, $line])<li><span class="muted" dir="ltr">{{ gmdate('i:s', intdiv($start, 1000)) }}</span> <span dir="auto">{{ $line }}</span></li>@endforeach</ol>
  @else<pre class="plain" dir="auto">{{ $text }}</pre>@endif
  @if ($forks)<h2>{{ __('community.forks_list') }}</h2><div class="feed">@include('community._cards', ['items' => $forks])</div>@endif
  <x-social.comments type="revision" :id="$c['id']" :data="$comments" :viewer="$viewer" :lang="$lang" />
</section>
@endsection
