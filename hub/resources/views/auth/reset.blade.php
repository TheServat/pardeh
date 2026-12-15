@extends('layouts.app')
@section('title', __('hub.reset_title').' · Pisheyar')
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.reset_title') }}</h1>
  @include('partials.errors')
  <form method="post" action="{{ url('/reset-password') }}" class="stack">@csrf
    <input type="hidden" name="token" value="{{ $token }}">
    <label>{{ __('hub.email') }}<input type="email" name="email" value="{{ $email }}" required dir="ltr"></label>
    <label>{{ __('hub.password') }}<input type="password" name="password" required minlength="10" autocomplete="new-password" dir="ltr"></label>
    <label>{{ __('hub.password_confirm') }}<input type="password" name="password_confirmation" required autocomplete="new-password" dir="ltr"></label>
    <button class="btn" type="submit">{{ __('hub.save') }}</button>
  </form>
</div>
@endsection
