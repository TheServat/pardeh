@extends('layouts.app')
@section('title', __('moderation.terms_title').' · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
@include('admin.moderation._flash')
<div class="panel"><h1>{{ __('moderation.settings_title') }}</h1>
  <form method="post" action="{{ url('/admin/moderation/settings') }}" class="stack">@csrf
    <label class="check"><input type="checkbox" name="autohide_enabled" value="1" @checked($settings['autohide_enabled'])> {{ __('moderation.autohide') }}</label>
    <p class="muted small">{{ __('moderation.autohide_hint') }}</p>
    <label>{{ __('moderation.threshold') }}<input type="number" name="autohide_threshold" min="0.5" max="1" step="0.01" value="{{ $settings['autohide_threshold'] }}" dir="ltr"></label>
    <fieldset><legend>{{ __('moderation.layers') }}</legend>
      @foreach (['openai', 'llm', 'youtube'] as $l)
        <label class="check"><input type="checkbox" name="layer_{{ $l }}" value="1" @checked($settings['layer_'.$l]) @disabled(! $configured[$l])> {{ __('moderation.layer.'.$l) }}
          @unless ($configured[$l]) <span class="muted small">({{ __('moderation.layer_not_configured') }})</span>@endunless @if ($open[$l]) <span class="pill">{{ __('moderation.layer_open') }}</span>@endif</label>
      @endforeach
    </fieldset>
    <button class="btn" type="submit">{{ __('moderation.save') }}</button>
  </form>
</div>
<div class="panel"><h2>{{ __('moderation.terms_title') }} <span class="muted small">{{ __('moderation.rules_version') }}: {{ $version }}</span></h2>
  <p class="muted">{{ __('moderation.terms_hint') }}</p>
  <nav class="subnav" aria-label="{{ __('moderation.terms_title') }}">@foreach (\App\Domain\Moderation\Rules::CATEGORIES as $c)<a class="{{ $category === $c ? 'on' : '' }}" href="{{ url('/admin/moderation/terms?category='.$c) }}">{{ __('moderation.category.'.$c) }}</a>@endforeach</nav>
  <form method="post" action="{{ url('/admin/moderation/terms') }}" class="row">@csrf<input type="hidden" name="category" value="{{ $category }}">
    <input type="text" name="term" required minlength="2" maxlength="120" placeholder="{{ __('moderation.term') }}" aria-label="{{ __('moderation.term') }}" dir="auto">
    <select name="lang" aria-label="{{ __('moderation.lang') }}"><option value="fa">fa</option><option value="en">en</option><option value="any">any</option></select>
    <select name="weight" aria-label="{{ __('moderation.weight') }}">@foreach ([1, 2, 3] as $w)<option value="{{ $w }}" @selected($w === 2)>{{ __('moderation.weights.'.$w) }}</option>@endforeach</select>
    <button class="btn small" type="submit">{{ __('moderation.add') }}</button></form>
  <table class="data"><thead><tr><th>{{ __('moderation.term') }}</th><th>{{ __('moderation.lang') }}</th><th>{{ __('moderation.weight') }}</th><th>{{ __('moderation.enabled') }}</th><th></th></tr></thead><tbody>
  @foreach ($terms as $t)
    <tr><td colspan="4"><form method="post" action="{{ url('/admin/moderation/terms') }}" class="row">@csrf<input type="hidden" name="id" value="{{ $t->id }}"><input type="hidden" name="category" value="{{ $category }}">
        <input type="text" name="term" value="{{ $t->term }}" maxlength="120" dir="auto" aria-label="{{ __('moderation.term') }}">
        <select name="lang" aria-label="{{ __('moderation.lang') }}">@foreach (['fa', 'en', 'any'] as $l)<option value="{{ $l }}" @selected($t->lang === $l)>{{ $l }}</option>@endforeach</select>
        <select name="weight" aria-label="{{ __('moderation.weight') }}">@foreach ([1, 2, 3] as $w)<option value="{{ $w }}" @selected((int) $t->weight === $w)>{{ __('moderation.weights.'.$w) }}</option>@endforeach</select>
        <label class="check"><input type="checkbox" name="enabled" value="1" @checked($t->enabled)> {{ __('moderation.enabled') }}</label>
        <button class="btn ghost small" type="submit">{{ __('moderation.save') }}</button></form></td>
      <td><form method="post" action="{{ url('/admin/moderation/terms/'.$t->id.'/delete') }}" class="inline">@csrf<button class="btn ghost small" type="submit">{{ __('hub.delete') }}</button></form></td></tr>
  @endforeach
  </tbody></table>
  <h3>{{ __('moderation.import') }}</h3>
  <form method="post" action="{{ url('/admin/moderation/terms/import') }}" class="stack">@csrf<input type="hidden" name="category" value="{{ $category }}">
    <select name="lang" aria-label="{{ __('moderation.lang') }}"><option value="fa">fa</option><option value="en">en</option><option value="any">any</option></select>
    <textarea name="lines" required maxlength="20000" dir="auto" aria-label="{{ __('moderation.import') }}"></textarea><button class="btn small" type="submit">{{ __('moderation.add') }}</button></form>
</div>
<div class="panel"><h2>{{ __('moderation.history') }}</h2>
  @foreach ($history as $h)<p class="muted small" dir="ltr">{{ $h->created_at }} · {{ $h->actor ?? __('moderation.system') }} · {{ $h->action }} · {{ $h->subject_id }}</p>@endforeach
</div>
@endsection
