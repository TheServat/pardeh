@extends('layouts.app')
@section('title', __('hub.confirm_password').' · Pisheyar')
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.confirm_password') }}</h1>
  @include('partials.errors')
  <form method="post" action="{{ url('/admin/confirm') }}" class="stack">@csrf
    <label>{{ __('hub.password') }}<input type="password" name="password" required autocomplete="current-password" dir="ltr"></label>
    <button class="btn" type="submit">{{ __('hub.save') }}</button>
  </form>
</div>
@endsection
