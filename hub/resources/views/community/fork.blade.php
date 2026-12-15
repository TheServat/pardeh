@extends('layouts.app')
@section('title', __('community.fork').' · Pisheyar')
@section('content')
<div class="panel"><h1>{{ __('community.fork') }}</h1><p class="muted" dir="auto">{{ $title }}</p><p class="muted">{{ __('community.fork_hint') }}</p>
  @include('partials.errors')
  <form method="post" action="{{ url('/community/revision/'.$rev->id.'/fork') }}" class="stack">@csrf
    <textarea name="content" class="code" required dir="ltr" aria-label="WebVTT">{{ old('content', $text) }}</textarea>
    <div class="row"><button class="btn" type="submit">{{ __('community.fork_go') }}</button><a class="btn ghost" href="{{ $p }}/community/revision/{{ $rev->id }}">←</a></div></form>
</div>
@endsection
