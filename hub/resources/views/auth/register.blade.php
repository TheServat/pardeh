@extends('layouts.app')
@section('title', __('hub.register').' · Pisheyar')
@section('description', __('hub.seo.register'))
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.register') }}</h1>
  @include('partials.errors')
  <form method="post" action="{{ url('/register') }}" class="stack">@csrf
    <label>{{ __('hub.name') }}<input type="text" name="name" value="{{ old('name') }}" required maxlength="80" autocomplete="name"></label>
    <label>{{ __('hub.email') }}<input type="email" name="email" value="{{ old('email') }}" required autocomplete="email" dir="ltr"></label>
    <label>{{ __('hub.password') }}<input type="password" name="password" required minlength="10" autocomplete="new-password" dir="ltr"></label>
    <label>{{ __('hub.password_confirm') }}<input type="password" name="password_confirmation" required autocomplete="new-password" dir="ltr"></label>
    @include('partials.captcha', ['action' => 'signup'])
    <button class="btn" type="submit">{{ __('hub.register') }}</button>
  </form>
  <p>@include('partials.messenger-buttons')</p>
  @if ($google)<p><a class="btn ghost" href="{{ url('/auth/google') }}">{{ __('hub.or_google') }}</a></p>@endif
  <p class="muted">{{ __('hub.have_account') }} <a href="{{ url('/login') }}">{{ __('hub.login') }}</a></p>
</div>
@endsection
