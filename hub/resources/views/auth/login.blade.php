@extends('layouts.app')
@section('title', __('hub.login').' · Pisheyar')
@section('description', __('hub.seo.login'))
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.login') }}</h1>
  @include('partials.errors')
  <form method="post" action="{{ url('/login') }}" class="stack">@csrf
    <label>{{ __('hub.email') }}<input type="email" name="email" value="{{ old('email') }}" required autocomplete="username" dir="ltr"></label>
    <label>{{ __('hub.password') }}<input type="password" name="password" required autocomplete="current-password" dir="ltr"></label>
    <label class="check"><input type="checkbox" name="remember" value="1"> {{ __('hub.remember') }}</label>
    @include('partials.captcha', ['action' => 'login'])
    <button class="btn" type="submit">{{ __('hub.login') }}</button>
  </form>
  <p>@include('partials.messenger-buttons')</p>
  @if ($google)<p><a class="btn ghost" href="{{ url('/auth/google') }}">{{ __('hub.or_google') }}</a></p>@endif
  <p class="muted"><a href="{{ url('/forgot-password') }}">{{ __('hub.forgot') }}</a>@if ($signup) · {{ __('hub.no_account') }} <a href="{{ url('/register') }}">{{ __('hub.register') }}</a>@endif</p>
</div>
@endsection
