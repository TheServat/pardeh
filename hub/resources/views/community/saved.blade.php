@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
<section class="sec community">
  <header class="sec-head"><h1>{{ __('community.saved') }}</h1></header>
  @include('community._head')
  @if ($playlists->isNotEmpty())<ul class="plain-list">@foreach ($playlists as $pl)<li><a href="{{ $p }}/community/playlist/{{ $pl->id }}" dir="auto">{{ $pl->title }}</a></li>@endforeach</ul>@endif
  <div class="feed">@include('community._cards', ['items' => $cards])</div>
  @if (! $cards && $playlists->isEmpty())<p class="muted">{{ __('community.saved_empty') }}</p>@endif
</section>
@endsection
