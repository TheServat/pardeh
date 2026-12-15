@extends('layouts.app')
@section('title', __('hub.messenger.enter_title').' · Pisheyar')
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.messenger.enter_title') }}</h1>
  <p><b dir="auto">{{ $account }}</b></p>
  <p class="muted">{{ __('hub.messenger.enter_hint') }}</p>
  <div class="row">
    <form method="post" action="{{ url('/auth/telegram/confirm') }}">@csrf<button class="btn" type="submit">{{ __('hub.messenger.enter_continue') }}</button></form>
    <a class="btn ghost" href="{{ url('/login') }}">{{ __('hub.messenger.cancel') }}</a>
  </div>
</div>
@endsection
