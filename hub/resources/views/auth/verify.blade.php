@extends('layouts.app')
@section('title', __('hub.verify_title').' · Pisheyar')
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.verify_title') }}</h1>
  <p>{{ __('hub.verify_text') }}</p>
  <form method="post" action="{{ url('/email/verification-notification') }}" class="stack">@csrf
    @include('partials.captcha', ['action' => 'verify_resend'])
    <button class="btn" type="submit">{{ __('hub.resend') }}</button>
  </form>
</div>
@endsection
