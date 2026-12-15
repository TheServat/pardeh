@extends('layouts.app')
@section('title', __('hub.profile.title').' · Pisheyar')
@section('content')
@php
  $cur = $u->avatar_kind === 'preset' ? $u->avatar_preset : null;
  $curBg = $u->avatar_bg ?: $colors[0];
  $av = fn ($k) => __('hub.profile.'.$k);
@endphp
<div class="panel narrow" id="profile" data-check-url="{{ url('/account/profile/username-check') }}"
     data-msg="{{ json_encode(['ok' => $av('ok'), 'invalid' => $av('err_invalid'), 'reserved' => $av('err_reserved'), 'blocked' => $av('err_blocked'), 'taken' => $av('err_taken'), 'cooldown' => $av('err_cooldown'), 'checking' => $av('checking')]) }}">
  <h1>{{ $first ? $av('welcome') : $av('title') }}</h1>
  @if ($first)<p class="muted">{{ $av('welcome_hint') }}</p>@endif
  @include('partials.errors')
  @if (session('profile_status'))<div class="flash" role="status">{{ session('profile_status') }}</div>@endif

  <form method="post" action="{{ url('/account/profile/username') }}" class="stack" id="username-form">@csrf
    <label>{{ $av('username') }}
      <input type="text" name="username" id="username" value="{{ old('username', $u->username) }}" required minlength="3" maxlength="20" pattern="[A-Za-z][A-Za-z0-9_.]{2,19}" autocomplete="off" autocapitalize="none" spellcheck="false" dir="ltr">
    </label>
    <p class="muted" id="username-state" role="status" aria-live="polite">{{ $av('rules') }}</p>
    @if ($u->username)<p class="muted">{{ $av('change_hint') }}</p>@endif
    <button class="btn" type="submit" id="username-save">{{ $first ? $av('continue') : $av('save') }}</button>
  </form>
</div>

<div class="panel narrow">
  <h2>{{ $av('avatar') }}</h2>
  <p><img class="avatar lg" src="{{ \App\Domain\Profile\AvatarService::url($u) }}" alt="" width="96" height="96">
  @if ($u->avatar_kind === 'upload' && $u->avatar_status === 'pending')<img class="avatar lg" src="{{ url('/account/profile/avatar/preview') }}?v={{ $u->avatar_version }}" alt="" width="96" height="96"></p><p class="flash">{{ $av('pending') }}</p><p>@endif</p>
  @if ($u->avatar_status === 'rejected')<p class="flash err">{{ $av('rejected') }}</p>@endif

  <form method="post" action="{{ url('/account/profile/avatar/preset') }}" class="stack">@csrf
    <fieldset class="colors"><legend>{{ $av('background') }}</legend>
      @foreach ($colors as $c)
        <label class="swatch"><input type="radio" name="bg" value="{{ $c }}" @checked(strtolower($curBg) === $c) data-color="{{ $c }}"><span class="dot" data-bg="{{ $c }}"></span></label>
      @endforeach
    </fieldset>
    <fieldset class="presets"><legend>{{ $av('pick') }}</legend>
      @foreach ($presets as $p)
        <label class="preset"><input type="radio" name="preset" value="{{ $p }}" @checked($cur === $p) required><img class="avatar" data-preset="{{ $p }}" src="{{ \App\Domain\Profile\AvatarService::presetUrl($p, $curBg) }}" alt="" width="56" height="56" loading="lazy"></label>
      @endforeach
    </fieldset>
    <button class="btn" type="submit">{{ $av('use_icon') }}</button>
  </form>

  <form method="post" action="{{ url('/account/profile/avatar/upload') }}" class="stack" enctype="multipart/form-data">@csrf
    <label>{{ $av('upload') }}<input type="file" name="image" accept="image/jpeg,image/png,image/webp" required></label>
    <p class="muted">{{ $av('upload_hint') }}</p>
    <button class="btn ghost" type="submit">{{ $av('upload_btn') }}</button>
  </form>
  <form method="post" action="{{ url('/account/profile/avatar/reset') }}">@csrf<button class="btn ghost small" type="submit">{{ $av('initials') }}</button></form>
  @unless ($first)<p><a href="{{ url('/account') }}">{{ __('hub.account') }}</a></p>@endunless
</div>
<script src="/assets/profile.js?v={{ filemtime(public_path('assets/profile.js')) }}"></script>
@endsection
