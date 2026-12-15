@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
<section class="sec community">
  @include('community._head')
  <article class="detail">
    <h1 dir="auto">{{ $pl->title }}</h1>
    <p class="muted"><a href="{{ $p }}/community/u/{{ $pl->user_id }}"><x-social.avatar :id="$pl->user_id" :size="28" /> {{ $pl->author }}</a> · <time datetime="{{ $pl->created_at }}">{{ \App\Social\Time::ago($pl->created_at, $lang) }}</time> · {{ __('community.items') }}: {{ $pl->items_count }}</p>
    @if ($pl->description)<p dir="auto">{{ $pl->description }}</p>@endif
    <x-social.actions type="playlist" :id="$pl->id" :counts="$counts" :liked="isset($mine['like:'.$pl->id])" :saved="isset($mine['save:'.$pl->id])" :url="'/community/playlist/'.$pl->id" :title="$pl->title" :viewer="$viewer" />
    <x-social.report type="playlist" :id="$pl->id" :viewer="$viewer" />
  </article>
  <ol class="cue-list">@foreach ($items as $it)<li dir="auto">@if ($it->video_id && isset($withSubs[(int) $it->video_id]))<a href="{{ $p }}/community/video/{{ $it->video_id }}">{{ $it->title }}</a>@else{{ $it->title }}@endif</li>@endforeach</ol>
  <x-social.comments type="playlist" :id="$pl->id" :data="$comments" :viewer="$viewer" :lang="$lang" />
</section>
@endsection
