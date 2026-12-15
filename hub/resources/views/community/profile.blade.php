@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
@php $profilePath = \App\Social\Name::path($u->id, $u->username); @endphp
<section class="sec community">
  @include('community._head')
  <header class="profile-head">
    <x-social.avatar :id="$u->id" :v="$u->avatar_version" :size="96" />
    <div>
      <h1 dir="auto">{{ $u->name }}</h1>
      <p class="muted" dir="auto">{{ $bio ?: __('community.no_bio') }}</p>
      <p class="stats"><a href="{{ $p }}{{ $profilePath }}/followers"><b>{{ $stats['followers'] }}</b> {{ __('community.followers') }}</a><a href="{{ $p }}{{ $profilePath }}/following"><b>{{ $stats['following'] }}</b> {{ __('community.following') }}</a><span><b>{{ $stats['shared'] }}</b> {{ __('community.shared_items') }}</span><span><b>{{ $stats['stars'] }}</b> {{ __('community.stars_received') }}</span>
        <span title="{{ __('community.lb_breakdown', ['s' => $points['breakdown']['subtitles'], 'r' => $points['breakdown']['roadmaps'], 't' => $points['breakdown']['stars']]) }}"><b>{{ $points['points'] }}</b> {{ __('community.points') }}</span></p>
      @if ($points['points'] > 0)<p class="muted small">{{ __('community.lb_breakdown', ['s' => $points['breakdown']['subtitles'], 'r' => $points['breakdown']['roadmaps'], 't' => $points['breakdown']['stars']]) }}</p>@endif
      <div class="row">
        @if ($viewer && $viewer->id !== $u->id)
          <form method="post" action="{{ url('/community/follow') }}" data-ajax class="inline">@csrf<input type="hidden" name="user" value="{{ $u->id }}"><input type="hidden" name="on" value="{{ $following ? 0 : 1 }}">
            <button class="btn {{ $following ? 'ghost' : '' }} small" type="submit" aria-pressed="{{ $following ? 'true' : 'false' }}">{{ __('community.'.($following ? 'unfollow' : 'follow')) }}</button></form>
        @elseif (! $viewer)<a class="btn small" href="{{ url('/login') }}">{{ __('community.follow') }}</a>@endif
        <x-social.share :url="$p.$profilePath" :title="$u->name" />
        <x-social.report type="profile" :id="$u->id" :viewer="$viewer" />
      </div>
    </div>
  </header>
  <nav class="tabs"><a href="{{ $p }}{{ $profilePath }}" @if ($tab === 'shared') aria-current="page" @endif>{{ __('community.tab_shared') }}</a><a href="{{ $p }}{{ $profilePath }}?tab=activity" @if ($tab === 'activity') aria-current="page" @endif>{{ __('community.tab_activity') }}</a></nav>
  @if ($tab === 'shared')
    @if ($playlists->isNotEmpty())<ul class="plain-list">@foreach ($playlists as $pl)<li><a href="{{ $p }}/community/playlist/{{ $pl->id }}" dir="auto">{{ $pl->title }}</a> <span class="muted">· {{ $pl->items_count }}</span></li>@endforeach</ul>@endif
    <div class="feed">@include('community._cards', ['items' => $cards])</div>
    @if (! $cards && $playlists->isEmpty())<p class="muted">{{ __('community.empty_feed') }}</p>@endif
    @if ($more)<p class="more"><a class="btn ghost" rel="next" href="{{ $p }}{{ $profilePath }}?page={{ $page + 1 }}">{{ __('community.more') }}</a></p>@endif
  @else
    <ul class="plain-list">@forelse ($activity as $a)<li><span class="pill">{{ $a['kind'] }}</span> <a href="{{ $a['url'] }}" dir="auto">{{ $a['text'] }}</a> <time class="muted">{{ \App\Social\Time::ago($a['at'], $lang) }}</time></li>@empty<li class="muted">{{ __('community.empty_feed') }}</li>@endforelse</ul>
  @endif
  <x-social.comments type="profile" :id="$u->id" :data="$comments" :viewer="$viewer" :lang="$lang" />
</section>
@endsection
