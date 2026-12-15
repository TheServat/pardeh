@extends('layouts.app')
@section('title', __('hub.messenger.wait_title', ['name' => __('hub.messenger.'.$provider)]).' · Pisheyar')
@section('content')
<div class="panel narrow" id="messenger-wait" data-status-url="{{ url('/auth/bale/status') }}" data-expires="{{ $expiresIn }}"
     data-expired="{{ __('hub.messenger.expired') }}" data-cancelled="{{ __('hub.messenger.cancelled') }}" data-failed="{{ __('hub.messenger.err_failed', ['name' => __('hub.messenger.'.$provider)]) }}"
     data-errors="{{ json_encode(collect(['phone_required', 'provider_taken', 'signup_closed', 'banned', 'identity_taken', 'phone_taken'])->mapWithKeys(fn ($k) => [$k => __('hub.messenger.err_'.$k, ['name' => __('hub.messenger.'.$provider)])])) }}">
  <h1>{{ __('hub.messenger.wait_title', ['name' => __('hub.messenger.'.$provider)]) }}</h1>
  @include('partials.errors')
  <p><a class="btn" id="open-link" href="{{ $link }}" dir="auto">{{ __('hub.messenger.wait_open', ['name' => __('hub.messenger.'.$provider)]) }}</a></p>
  <div id="qr-box">
    <p class="muted">{{ __('hub.messenger.wait_scan') }}</p>
    <div id="qr" class="qr" data-link="{{ $link }}" role="img" aria-label="QR"></div>
  </div>
  <p>{{ __('hub.messenger.wait_steps') }}</p>
  <p class="muted">{{ __('hub.messenger.in_minutes') }}</p>
  <p id="state" class="flash" role="status">{{ __('hub.messenger.waiting') }}</p>
  <div class="row">
    <form method="post" action="{{ url('/auth/bale/start') }}" id="retry" hidden>@csrf<button class="btn" type="submit">{{ __('hub.messenger.retry') }}</button></form>
    <form method="post" action="{{ url('/auth/bale/cancel') }}">@csrf<button class="btn ghost" type="submit">{{ __('hub.messenger.cancel') }}</button></form>
  </div>
  <form method="post" action="{{ url('/auth/bale/complete') }}" id="complete" hidden>@csrf</form>
</div>
<script src="/assets/qrcode.js?v={{ filemtime(public_path('assets/qrcode.js')) }}"></script>
<script src="/assets/messenger.js?v={{ filemtime(public_path('assets/messenger.js')) }}"></script>
@endsection
