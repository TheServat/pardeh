@extends('layouts.app')
@section('title', __('hub.2fa_title').' · Pisheyar')
@section('content')
<div class="panel narrow">
  <h1>{{ __('hub.2fa_title') }}</h1>
  @if ($mode === 'setup')
    <p>{{ __('hub.2fa_setup') }}</p>
    <p><code class="k">{{ $secret }}</code></p>
    <p class="muted"><code class="k">{{ $uri }}</code></p>
  @endif
  @include('partials.errors')
  <form method="post" action="{{ url('/admin/2fa'.($mode === 'setup' ? '/setup' : '')) }}" class="stack">@csrf
    <label>{{ __('hub.2fa_code') }}<input type="text" name="code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required autocomplete="one-time-code" dir="ltr"></label>
    <button class="btn" type="submit">{{ __('hub.save') }}</button>
  </form>
</div>
@endsection
