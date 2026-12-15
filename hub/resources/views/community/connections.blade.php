@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
@php $profilePath = \App\Social\Name::path($u->id, $u->username); @endphp
<section class="sec community">
  @include('community._head')
  <header class="profile-head">
    <x-social.avatar :id="$u->id" :v="$u->avatar_version" :size="48" />
    <div>
      <h1 dir="auto"><a href="{{ $p }}{{ $profilePath }}">{{ $u->name }}</a></h1>
      <nav class="tabs"><a href="{{ $p }}{{ $profilePath }}/followers" @if ($direction === 'followers') aria-current="page" @endif>{{ __('community.followers') }}</a><a href="{{ $p }}{{ $profilePath }}/following" @if ($direction === 'following') aria-current="page" @endif>{{ __('community.following') }}</a></nav>
    </div>
  </header>
  <ul class="plain-list people">
    @forelse ($data['items'] as $m)
      <li class="row">
        <a href="{{ $p }}{{ \App\Social\Name::path($m['id'], $m['username']) }}"><x-social.avatar :id="$m['id']" :v="$m['avatar_version']" :size="40" /> <span dir="auto">{{ $m['name'] }}</span></a>
        @if ($viewer && $viewer->id !== $m['id'])
          <form method="post" action="{{ url('/community/follow') }}" data-ajax class="inline">@csrf<input type="hidden" name="user" value="{{ $m['id'] }}"><input type="hidden" name="on" value="{{ $m['is_following'] ? 0 : 1 }}">
            <button class="btn {{ $m['is_following'] ? 'ghost' : '' }} small" type="submit" aria-pressed="{{ $m['is_following'] ? 'true' : 'false' }}">{{ __('community.'.($m['is_following'] ? 'unfollow' : 'follow')) }}</button></form>
        @elseif (! $viewer)<a class="btn small" href="{{ url('/login') }}">{{ __('community.follow') }}</a>@endif
      </li>
    @empty
      <li class="muted">{{ __('community.no_people') }}</li>
    @endforelse
  </ul>
  @if ($data['next'])<p class="more"><a class="btn ghost" rel="next" href="?after={{ $data['next'] }}">{{ __('community.more') }}</a></p>@endif
</section>
@endsection
