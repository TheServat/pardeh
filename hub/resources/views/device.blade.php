@extends('layouts.app')
@section('title', __('hub.device.title').' · Pisheyar')
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.device.title') }}</h1>
  <form method="post" action="{{ url('/device') }}" class="stack">@csrf
    <label>{{ __('hub.device.code') }}<input type="text" name="user_code" value="{{ $code }}" maxlength="12" required dir="ltr" autocomplete="off"></label>
    <div class="row">
      <button class="btn" name="action" value="approve">{{ __('hub.device.approve') }}</button>
      <button class="btn ghost" name="action" value="deny">{{ __('hub.device.deny') }}</button>
    </div>
  </form>
</div>
@endsection
