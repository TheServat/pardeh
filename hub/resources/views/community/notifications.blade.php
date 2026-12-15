@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}">@endsection
@section('content')
<section class="sec community">
  <header class="sec-head"><h1>{{ __('community.notifications') }}</h1></header>
  @include('community._head')
  <ul class="plain-list">
    @forelse ($items as $n)
      @php $url = $n->type === 'follow' ? $p.'/community/u/'.$n->actor_id : (\App\Social\Registry::has($n->subject_type) ? $p.\App\Social\Registry::get($n->subject_type)->url((int) $n->subject_id, 'fa') : '#'); @endphp
      <li @if (! $n->read_at) class="unread" @endif><a href="{{ $url }}">{{ __('community.n_'.$n->type, ['name' => $n->actor_name, 'what' => $labels[$n->id] ?? '']) }}</a> <time class="muted">{{ \App\Social\Time::ago($n->created_at, $lang) }}</time></li>
    @empty<li class="muted">{{ __('community.no_notifications') }}</li>@endforelse
  </ul>
</section>
@endsection
