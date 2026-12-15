@extends('layouts.app')
@section('title', __('hub.account').' · Pisheyar')
@section('content')
@php $u = auth()->user(); @endphp
<div class="panel">
  <div class="row"><img class="avatar" src="{{ \App\Domain\Profile\AvatarService::url($u) }}" alt="" width="64" height="64"><div><h1>{{ $u->name }}</h1>
  <p dir="ltr"><b>{{ '@'.$u->username }}</b> · <a href="{{ url('/account/profile') }}">{{ __('hub.profile.edit') }}</a></p></div></div>
  <p class="muted" dir="ltr">{{ $u->email ?? __('hub.messenger.no_email') }}</p>
  @include('partials.errors')
  @if (session('messenger_status'))<div class="flash" role="status">{{ session('messenger_status') }}</div>@endif
</div>
@if (count($messengers) > 0)
<div class="panel">
  <h2>{{ __('hub.messenger.methods') }}</h2>
  @if ($u->phone)<p class="muted">{{ __('hub.messenger.phone') }}: <span dir="ltr">{{ \App\Domain\Messenger\Phone::mask($u->phone) }}</span></p>@endif
  @foreach ($messengers as $p)
    <div class="row"><b>{{ __('hub.messenger.'.$p) }}</b>
      @if (in_array($p, $linked, true))
        <form method="post" action="{{ url('/account/identities/'.$p.'/unlink') }}" class="inline">@csrf<button class="btn ghost small" type="submit">{{ __('hub.messenger.unlink') }}</button></form>
      @else
        <form method="post" action="{{ url($p === 'telegram' ? '/auth/telegram' : '/auth/bale/start') }}" class="inline">@csrf<button class="btn ghost small" type="submit">{{ __('hub.messenger.link') }}</button></form>
      @endif
    </div>
  @endforeach
</div>
@endif
<div class="panel">
  <h2>{{ __('hub.devices') }}</h2>
  @forelse ($devices as $d)
    <div class="row"><b>{{ $d->name }}</b><span class="pill">{{ $d->platform }}</span>
      <form method="post" action="{{ url('/account/devices/'.$d->id.'/revoke') }}" class="inline">@csrf<button class="btn ghost small" type="submit">{{ __('hub.revoke') }}</button></form></div>
  @empty
    <p class="muted">{{ __('hub.devices_none') }}</p>
  @endforelse
  <p><a class="btn ghost" href="{{ url('/device') }}">{{ __('hub.device.title') }}</a></p>
</div>
@include('community.account-panel')
<div class="panel">
  <p><a class="btn ghost" href="{{ url('/account/export') }}">{{ __('hub.export') }}</a></p>
</div>
@unless ($u->isAdmin())
<div class="panel">
  <h2>{{ __('hub.delete_account') }}</h2>
  <p class="muted">{{ __('hub.delete_hint') }}</p>
  <form method="post" action="{{ url('/account/delete') }}" class="stack">@csrf
    <label>{{ __('hub.delete_mode') }}<select name="mode"><option value="anonymise">{{ __('hub.anonymise') }}</option><option value="delete">{{ __('hub.remove') }}</option></select></label>
    @if ($u->password !== null)
    <label>{{ __('hub.confirm_password') }}<input type="password" name="password" required autocomplete="current-password" dir="ltr"></label>
    @else
    <label>{{ __('hub.messenger.delete_confirm_word') }}<input type="text" name="confirm_word" required autocomplete="off" dir="ltr"></label>
    @endif
    <button class="btn danger" type="submit">{{ __('hub.delete_account') }}</button>
  </form>
</div>
@endunless
@endsection
