@extends('layouts.app')
@section('title', __('hub.forgot').' · Pisheyar')
@section('description', __('hub.seo.forgot'))
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.forgot') }}</h1>
  @include('partials.errors')
  <form method="post" action="{{ url('/forgot-password') }}" class="stack">@csrf
    <label>{{ __('hub.email') }}<input type="email" name="email" required autocomplete="email" dir="ltr"></label>
    @include('partials.captcha', ['action' => 'reset'])
    <button class="btn" type="submit">{{ __('hub.send_reset') }}</button>
  </form>
</div>
@endsection
