@extends('layouts.app')
@section('title', 'Settings · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
@php $flag = fn ($k, $label) => '<label class="check"><input type="checkbox" name="'.str_replace('.', '_', $k).'" value="1" '.(($s[$k] ?? false) ? 'checked' : '').'> '.e($label).'</label>'; @endphp
<form method="post" action="{{ url('/admin/settings') }}" class="stack">@csrf
  @include('partials.errors')
  <div class="panel stack"><h2>Site</h2>
    <label>Site name<input type="text" name="site_name" value="{{ old('site_name', $s['site.name']) }}" required maxlength="60"></label>
    <label>Organisation name<input type="text" name="org_name" value="{{ old('org_name', $s['site.org_name']) }}" required maxlength="80"></label>
    <label>Repository URL<input type="url" name="repo_url" value="{{ old('repo_url', $s['site.repo_url']) }}" required dir="ltr"></label>
    <label>Contact email<input type="email" name="contact_email" value="{{ old('contact_email', $s['site.contact_email']) }}" dir="ltr"></label>
    <label>Social links (JSON list of label and url)<textarea name="social" class="code short">{{ old('social', $s['site.social'] ? json_encode($s['site.social'], JSON_UNESCAPED_SLASHES) : '') }}</textarea></label>
  </div>
  <div class="panel stack"><h2>Accounts</h2>
    {!! $flag('signup.enabled', 'Sign-up is open') !!}
    {!! $flag('google.enabled', 'Google sign-in (needs the Google keys in the server environment)') !!}
    {!! $flag('leaderboard.enabled', 'Public leaderboard') !!}
  </div>
  <div class="panel stack"><h2>Captcha (Kelid)</h2>
    <label>Difficulty<select name="captcha_level">@foreach (['easy', 'normal', 'hard'] as $l)<option value="{{ $l }}" @selected(old('captcha_level', $s['captcha.level']) === $l)>{{ $l }}</option>@endforeach</select></label>
    {!! $flag('captcha.signup', 'Sign-up') !!}{!! $flag('captcha.login', 'Sign-in after repeated failures') !!}{!! $flag('captcha.reset', 'Password reset') !!}
    {!! $flag('captcha.verify_resend', 'Resend verification email') !!}{!! $flag('captcha.device', 'Device code requests') !!}{!! $flag('captcha.report', 'Anonymous reports') !!}
    {!! $flag('captcha.contact', 'Contact form') !!}{!! $flag('captcha.costly', 'Costly actions') !!}
  </div>
  <div class="panel stack"><h2>Downloads</h2>
    {!! $flag('releases.mirror', 'Mirror release files on this server (verified by SHA256)') !!}
    <label>Google Play URL (shown next to the Android button; leave empty to hide)<input type="url" name="play_url" value="{{ old('play_url', $s['site.play_url']) }}" dir="ltr" placeholder="https://play.google.com/store/apps/details?id=…"></label>
    @foreach (['windows', 'macos', 'linux', 'android'] as $p)<label class="check"><input type="checkbox" name="platform_{{ $p }}" value="1" @checked($s['releases.platforms'][$p] ?? true)> Show {{ $p }}</label>@endforeach
  </div>
  <div class="panel stack"><h2>Search engines and AI crawlers</h2>
    <label>Extra robots.txt lines<textarea name="robots_extra" class="code short">{{ old('robots_extra', $s['robots.extra']) }}</textarea></label>
    <label>Extra llms.txt text<textarea name="llms_text" class="code short">{{ old('llms_text', $s['llms.text']) }}</textarea></label>
  </div>
  <button class="btn" type="submit">Save settings</button>
</form>
@endsection
