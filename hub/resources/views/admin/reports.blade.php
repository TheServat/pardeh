@extends('layouts.app')
@section('title', __('moderation.queue_title').' · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
@include('admin.moderation._flash')
<div class="panel" id="queue"><h1>{{ __('moderation.queue_title') }}</h1>
  <form method="get" class="row" role="search">
    <label class="inline-label">{{ __('moderation.filter') }}
      <select name="category" onchange="this.form.submit()"><option value="">{{ __('moderation.all') }}</option>@foreach ([...\App\Domain\Moderation\Rules::FLAG_CATEGORIES, 'other'] as $c)<option value="{{ $c }}" @selected($category === $c)>{{ __('moderation.category.'.$c) }}</option>@endforeach</select></label>
    <label class="inline-label"><select name="type" onchange="this.form.submit()" aria-label="type"><option value="">{{ __('moderation.all') }}</option>@foreach (\App\Domain\Moderation\Subjects::TYPES as $t)<option value="{{ $t }}" @selected($type === $t)>{{ __('moderation.type.'.$t) }}</option>@endforeach</select></label>
    <noscript><button class="btn small" type="submit">{{ __('moderation.filter') }}</button></noscript>
  </form>
  <p class="muted">{{ __('moderation.queue_hint') }}</p>
  @forelse ($items as $i)
    <article class="qitem" tabindex="0" data-key="{{ $i['key'] }}" aria-label="{{ $i['label'] }}">
      <div class="row">
        <span class="pill sev" title="{{ __('moderation.severity') }}">{{ number_format($i['severity'] * 100) }}%</span>
        @foreach ($i['categories'] as $c)<span class="pill">{{ __('moderation.category.'.$c) }}</span>@endforeach
        <span class="pill">{{ __('moderation.type_one.'.$i['type']) }}</span>
        <b><a href="{{ url('/admin/content/'.$i['type'].'/'.$i['id']) }}" data-open>{{ $i['label'] }}</a></b>
        @if ($i['hidden'])<span class="pill">{{ __('moderation.hidden') }}</span>@endif
      </div>
      @foreach ($i['flags'] as $f)
        <p class="muted small">{{ __('moderation.source.'.$f['source']) }} · {{ __('moderation.category.'.$f['category']) }} · {{ __('moderation.score') }} {{ number_format($f['score'], 2) }}
          @if (! empty($f['evidence']['matches']))· @foreach ($f['evidence']['matches'] as $m)<code dir="auto">{{ $m['term'] }}</code> “{{ $m['snippet'] }}” @endforeach @endif
          @if (! empty($f['evidence']['reason']))· {{ $f['evidence']['reason'] }} @endif</p>
      @endforeach
      @foreach ($i['reports'] as $r)
        <p class="muted small">{{ __('moderation.reasons.'.$r['reason']) }}@if ($r['repeats']) ×{{ $r['repeats'] + 1 }}@endif @if ($r['note'])· <span dir="auto">{{ $r['note'] }}</span>@endif</p>
      @endforeach
      <div class="row">
        <form method="post" action="{{ url('/admin/moderation/act') }}" class="inline">@csrf<input type="hidden" name="type" value="{{ $i['type'] }}"><input type="hidden" name="id" value="{{ $i['id'] }}"><input type="hidden" name="expected_hidden" value="{{ (int) $i['hidden'] }}">
          <button class="btn small" name="action" value="{{ $i['hidden'] ? 'restore' : 'hide' }}" type="submit" @if (! $i['hidden']) data-act="hide" @endif>{{ __($i['hidden'] ? 'moderation.restore' : 'moderation.hide') }}</button>
          <button class="btn ghost small" name="action" value="dismiss" type="submit" data-act="dismiss">{{ __('moderation.dismiss') }}</button></form>
        @if (auth()->user()->isAdmin())
          @if (in_array($i['type'], ['video', 'revision', 'playlist'], true))
          <form method="post" action="{{ url('/admin/moderation/delete') }}" class="inline row">@csrf<input type="hidden" name="type" value="{{ $i['type'] }}"><input type="hidden" name="id" value="{{ $i['id'] }}">
            <input type="text" name="reason" required maxlength="300" placeholder="{{ __('moderation.reason') }}" aria-label="{{ __('moderation.reason') }}"><button class="btn danger small" type="submit">{{ __('moderation.delete') }}</button></form>
          @endif
          @if ($i['uploader_id'])<form method="post" action="{{ url('/admin/moderation/ban') }}" class="inline">@csrf<input type="hidden" name="user_id" value="{{ $i['uploader_id'] }}"><button class="btn ghost small" type="submit">{{ __('moderation.ban') }}</button></form>@endif
        @endif
      </div>
    </article>
  @empty
    <p class="muted">{{ __('moderation.queue_empty') }}</p>
  @endforelse
</div>
<script src="/assets/moderation.js" defer></script>
@endsection
