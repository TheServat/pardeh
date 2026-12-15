@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
<section class="sec community">
  @include('community._head')
  <article class="detail">
    @if ($thumb)<img class="hero" src="{{ $thumb }}" alt="" referrerpolicy="no-referrer" width="480" height="270">@endif
    <h1 dir="auto">{{ $video->title }}</h1>
    <p class="muted" dir="auto">{{ $video->channel }}@if ($video->duration_s) · {{ gmdate($video->duration_s >= 3600 ? 'G:i:s' : 'i:s', $video->duration_s) }}@endif</p>
    <p>@if ($youtube)<a class="btn ghost small" href="{{ $youtube }}" rel="noopener nofollow" target="_blank">{{ __('community.open_youtube') }}</a>@endif</p>
    <x-social.actions type="video" :id="$video->id" :counts="$counts" :liked="isset($mine['like:'.$video->id])" :saved="isset($mine['save:'.$video->id])" :url="'/community/video/'.$video->id" :title="$video->title" :viewer="$viewer" />
    <x-social.report type="video" :id="$video->id" :viewer="$viewer" />
  </article>
  <h2>{{ __('community.tracks') }}</h2>
  @forelse ($groups as $language => $items)
    <h3 class="lang-h"><span class="pill">{{ $language }}</span></h3>
    <div class="feed">@include('community._cards', ['items' => $items])</div>
  @empty<p class="muted">{{ __('community.no_tracks') }}</p>@endforelse
  <x-social.comments type="video" :id="$video->id" :data="$comments" :viewer="$viewer" :lang="$lang" />
</section>
@endsection
