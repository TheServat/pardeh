@extends('layouts.app')
@section('title', ($r['title'] ?: __('learn.new_roadmap')).' · Pisheyar')
@section('wrapclass', 'wide')
@section('head')<link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}"><script defer src="/assets/builder.js?v={{ filemtime(public_path('assets/builder.js')) }}"></script>@endsection
@php $act = fn (string $a, $t = null) => url($base.'/'.$r['id'].'/'.$a.($t ? '/'.$t : '')); $c = $r; @endphp
@section('content')
@if ($admin)@include('admin._nav')@endif
<div id="builder" data-base="{{ url($base) }}" data-id="{{ $r['id'] }}" data-version="{{ $r['version'] }}" data-csrf="{{ csrf_token() }}" data-msg-conflict="{{ __('learn.error.conflict') }}" data-msg-moved="{{ __('learn.moved') }}">
<div class="bhead">
  <h1>{{ $r['title'] ?: __('learn.untitled') }}</h1>
  @include('learn.partials.badge', ['c' => $c])
  <span class="pill">@if ($r['hidden']){{ __('learn.state_hidden') }}@elseif ($r['published']){{ __('learn.state_published') }}@else{{ __('learn.state_draft') }}@endif</span>
  <a class="btn ghost small" href="{{ $act('preview') }}" target="_blank">{{ __('learn.preview') }}</a>
  @if ($r['published'] && ! $r['hidden'])<a class="btn ghost small" href="{{ url('/learn/'.$r['slug']) }}" target="_blank">{{ __('learn.view_public') }}</a>@endif
</div>
@include('partials.errors')
<div id="live" class="sr" role="status" aria-live="polite"></div>
@if ($r['attention'] > 0)<div class="flash err" role="alert">{{ __('learn.attention', ['n' => $r['attention']]) }}</div>@endif
@if ($r['hidden'])<div class="flash err" role="alert">{{ __('learn.hidden_note') }} @if ($r['hidden_reason']) ({{ $r['hidden_reason'] }})@endif</div>@endif
@if ($r['promoted'] ?? false)<p class="muted">{{ __('learn.promoted_note') }}</p>@endif

<fieldset @disabled(! $canEdit) class="nofs">
<form method="post" action="{{ $act('save') }}" class="panel bform" id="f-roadmap">
  @csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v>
  <h2>{{ __('learn.details') }}</h2>
  <div class="two"><label>{{ __('learn.title_fa') }}<input name="title_fa" value="{{ old('title_fa', $r['title_fa']) }}" maxlength="200" dir="rtl"></label>
  <label>{{ __('learn.title_en') }}<input name="title_en" value="{{ old('title_en', $r['title_en']) }}" maxlength="200" dir="ltr"></label></div>
  <div class="two"><label>{{ __('learn.summary_fa') }}<textarea name="summary_fa" rows="2" maxlength="600" dir="rtl">{{ old('summary_fa', $r['row']->summary_fa) }}</textarea></label>
  <label>{{ __('learn.summary_en') }}<textarea name="summary_en" rows="2" maxlength="600" dir="ltr">{{ old('summary_en', $r['row']->summary_en) }}</textarea></label></div>
  <div class="two"><label>{{ __('learn.description_fa') }} <small>Markdown</small><textarea name="description_fa" rows="5" maxlength="12000" dir="auto">{{ old('description_fa', $r['row']->description_fa) }}</textarea></label>
  <label>{{ __('learn.description_en') }} <small>Markdown</small><textarea name="description_en" rows="5" maxlength="12000" dir="auto">{{ old('description_en', $r['row']->description_en) }}</textarea></label></div>
  <div class="three">
    <label>{{ __('learn.level') }}<select name="level">@foreach ($levels as $lv)<option value="{{ $lv }}" @selected(old('level', $r['level']) === $lv)>{{ __('learn.level_'.$lv) }}</option>@endforeach</select></label>
    <label>{{ __('learn.hours') }}<input type="number" name="estimated_hours" min="0" max="5000" value="{{ old('estimated_hours', $r['row']->estimated_hours) }}" placeholder="{{ __('learn.hours_auto') }}"></label>
    <label>{{ __('learn.cover') }}<input type="url" name="cover_url" value="{{ old('cover_url', $r['row']->cover_url) }}" placeholder="https://" dir="ltr" maxlength="500"></label>
  </div>
  <label>{{ __('learn.category') }}<select name="category_id"><option value="">—</option>
    @php $flat = function ($nodes, $depth = 0) use (&$flat) { foreach ($nodes as $n) { yield [$n, $depth]; yield from $flat($n['children'], $depth + 1); } }; @endphp
    @foreach ($flat($categories) as [$n, $d])<option value="{{ $n['id'] }}" @selected((int) old('category_id', $r['row']->category_id) === $n['id'])>{{ str_repeat('— ', $d) }}{{ $n['name'] }}@unless ($n['published']) ({{ __('learn.state_draft') }})@endunless</option>@endforeach</select></label>
  @unless ($admin)<label>{{ __('learn.suggest_category') }}<input name="suggested_category" value="{{ old('suggested_category', $r['suggested_category']) }}" maxlength="150"><small>{{ __('learn.suggest_category_hint') }}</small></label>
  @elseif ($r['suggested_category'])<p class="muted">{{ __('learn.suggested') }}: <b>{{ $r['suggested_category'] }}</b></p>@endunless
  <label>{{ __('learn.tags') }}<input name="tags" value="{{ old('tags', $tagsText) }}" maxlength="400"><small>{{ __('learn.tags_hint') }}</small></label>
  <label>{{ __('learn.prerequisites') }}<select name="prerequisites[]" multiple size="4">@foreach ($others as $o)<option value="{{ $o->id }}" @selected(in_array($o->id, (array) old('prerequisites', $r['prerequisite_ids'])))>{{ $o->title_en ?: $o->title_fa }} ({{ __('learn.'.$o->origin) }})</option>@endforeach</select></label>
  @if ($isAdmin && $admin)<label class="check"><input type="checkbox" name="featured" value="1" @checked(old('featured', $r['featured']))> {{ __('learn.featured') }}</label>@endif
  <button class="btn" type="submit">{{ __('learn.save') }}</button>
</form>

<section class="panel" aria-labelledby="sec-h">
  <h2 id="sec-h">{{ __('learn.sections_steps') }}</h2>
  <p class="muted">{{ __('learn.reorder_hint') }}</p>
  <ol class="bsections" id="sections" data-reorder="sections">
  @foreach ($r['sections'] as $s)
    <li class="bsec" data-id="{{ $s['id'] }}" draggable="true" id="section-{{ $s['id'] }}">
      <div class="bsec-head">
        <span class="grip" aria-hidden="true">⋮⋮</span>
        <form method="post" action="{{ $act('section-update', $s['id']) }}" class="row grow">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v>
          <input name="title_fa" value="{{ $s['title_fa'] }}" placeholder="{{ __('learn.title_fa') }}" dir="rtl" aria-label="{{ __('learn.title_fa') }}"><input name="title_en" value="{{ $s['title_en'] }}" placeholder="{{ __('learn.title_en') }}" dir="ltr" aria-label="{{ __('learn.title_en') }}">
          <button class="btn ghost small" type="submit">{{ __('learn.save') }}</button></form>
        <span class="mv"><button type="button" class="chip tiny" data-move="up" aria-label="{{ __('learn.move_up') }}">↑</button><button type="button" class="chip tiny" data-move="down" aria-label="{{ __('learn.move_down') }}">↓</button></span>
        <form method="post" action="{{ $act('section-delete', $s['id']) }}" class="inline" onsubmit="return confirm('{{ __('learn.confirm_delete') }}')">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v><button class="chip tiny danger" type="submit">{{ __('learn.delete') }}</button></form>
      </div>
      <ol class="bsteps" data-section="{{ $s['id'] }}">
        @foreach ($s['steps'] as $st)
          <li class="bstep @if ($st['needs_attention']) attn @endif" data-id="{{ $st['id'] }}" draggable="true" id="step-{{ $st['id'] }}">
            <div class="bstep-head"><span class="grip" aria-hidden="true">⋮⋮</span><img src="{{ $st['thumbnail'] }}" alt="" width="64" height="36" loading="lazy">
              <span class="grow"><b>{{ $st['title'] }}</b> <small class="muted">{{ $st['youtube_id'] }}@if ($st['duration_s']) · {{ \App\Domain\Roadmaps\Fmt::duration($st['duration_s'], 'en') }}@endif</small>
                @foreach (['en', 'fa'] as $l)<span class="chip tiny {{ $st['subtitles'][$l] ? ($st['subtitles'][$l]['fallback'] ? 'warn' : 'ok') : '' }}">{{ strtoupper($l) }}@if ($st['subtitles'][$l] && $st['subtitles'][$l]['fallback']) ⚠@endif</span>@endforeach
                @if ($st['needs_attention'])<span class="attn-note">{{ __('learn.fallback_note') }}</span>@endif</span>
              <span class="mv"><button type="button" class="chip tiny" data-move="up" aria-label="{{ __('learn.move_up') }}">↑</button><button type="button" class="chip tiny" data-move="down" aria-label="{{ __('learn.move_down') }}">↓</button></span>
            </div>
            <details class="bstep-edit" data-step="{{ $st['id'] }}"><summary>{{ __('learn.edit_lesson') }}</summary>
              <form method="post" action="{{ $act('step-update', $st['id']) }}" class="bform">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v>
                <div class="two"><label>{{ __('learn.title_fa') }}<input name="title_fa" value="{{ $st['title_fa'] }}" maxlength="250" dir="rtl" placeholder="{{ $st['yt_title'] }}"></label>
                <label>{{ __('learn.title_en') }}<input name="title_en" value="{{ $st['title_en'] }}" maxlength="250" dir="ltr" placeholder="{{ $st['yt_title'] }}"></label></div>
                <label>{{ __('learn.duration_s') }}<input type="number" name="duration_s" min="0" max="86400" value="{{ $st['duration_s'] }}"></label>
                <div class="subpick" data-choices="{{ url($base.'/'.$r['id'].'/steps/'.$st['id'].'/choices') }}" data-video="{{ $st['video_id'] }}">
                  <h4>{{ __('learn.subtitles') }}</h4>
                  <input type="hidden" name="rev_en_id" value="{{ $st['rev_en_id'] }}"><input type="hidden" name="rev_fa_id" value="{{ $st['rev_fa_id'] }}">
                  <div class="pick-body muted">@if ($st['video_id'] === null){{ __('learn.no_hub_video') }}@else{{ __('learn.loading') }}@endif</div>
                </div>
                <div class="two"><label>{{ __('learn.notes_fa') }} <small>Markdown</small><textarea name="notes_fa" rows="4" maxlength="8000" dir="auto">{{ $st['notes_fa'] }}</textarea></label>
                <label>{{ __('learn.notes_en') }} <small>Markdown</small><textarea name="notes_en" rows="4" maxlength="8000" dir="auto">{{ $st['notes_en'] }}</textarea></label></div>
                <div class="two"><label>{{ __('learn.practice_fa') }}<textarea name="practice_fa" rows="3" maxlength="4000" dir="auto">{{ $st['practice_fa'] }}</textarea></label>
                <label>{{ __('learn.practice_en') }}<textarea name="practice_en" rows="3" maxlength="4000" dir="auto">{{ $st['practice_en'] }}</textarea></label></div>
                <label>{{ __('learn.links') }}<textarea name="links_text" rows="3" maxlength="1500" dir="ltr" placeholder="Docs | https://...">{{ collect($st['links'])->map(fn ($l) => $l['label'].' | '.$l['url'])->implode("\n") }}</textarea><small>{{ __('learn.links_hint') }}</small></label>
                <label class="check"><input type="checkbox" name="refresh" value="1"> {{ __('learn.refresh_meta') }}</label>
                <button class="btn small" type="submit">{{ __('learn.save') }}</button>
              </form>
              <form method="post" action="{{ $act('step-delete', $st['id']) }}" class="inline" onsubmit="return confirm('{{ __('learn.confirm_delete') }}')">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v><button class="chip tiny danger" type="submit">{{ __('learn.delete') }}</button></form>
            </details>
          </li>
        @endforeach
      </ol>
      <form method="post" action="{{ $act('step-add', $s['id']) }}" class="row addstep" data-lookup="{{ url($base.'/lookup') }}">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v>
        <input type="url" name="link" required placeholder="{{ __('learn.paste_youtube') }}" dir="ltr" maxlength="300" aria-label="{{ __('learn.paste_youtube') }}" class="grow">
        <button class="btn small" type="submit">{{ __('learn.add_lesson') }}</button><span class="lookup-out muted" role="status"></span>
      </form>
    </li>
  @endforeach
  </ol>
  <form method="post" action="{{ $act('section-add') }}" class="row">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v>
    <input name="title_fa" placeholder="{{ __('learn.title_fa') }}" dir="rtl"><input name="title_en" placeholder="{{ __('learn.title_en') }}" dir="ltr"><button class="btn ghost small" type="submit">{{ __('learn.add_section') }}</button></form>
</section>

<section class="panel row wrap-actions">
  @if ($r['published'])<form method="post" action="{{ $act('unpublish') }}">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v><button class="btn ghost" type="submit">{{ __('learn.unpublish') }}</button></form>
  @else
    <form method="post" action="{{ $act('publish') }}" class="row">@csrf <input type="hidden" name="v" value="{{ $r['version'] }}" data-v>
      @unless ($admin)@include('partials.captcha', ['action' => 'costly'])<p class="muted">{{ __('learn.publish_rules') }}</p>@endunless
      <button class="btn" type="submit">{{ __('learn.publish') }}</button></form>
  @endif
  <form method="post" action="{{ $act('duplicate') }}">@csrf <button class="btn ghost" type="submit">{{ __('learn.duplicate') }}</button></form>
  <form method="post" action="{{ $act('delete') }}" onsubmit="return confirm('{{ __('learn.confirm_delete') }}')">@csrf <button class="btn ghost danger" type="submit">{{ __('learn.delete') }}</button></form>
</section>
</fieldset>

@if ($admin && $canModerate)
<section class="panel row wrap-actions"><h2>{{ __('learn.moderation') }}</h2>
  @if ($isAdmin)
    <form method="post" action="{{ $act('feature') }}">@csrf <input type="hidden" name="on" value="{{ $r['featured'] ? 0 : 1 }}"><button class="btn ghost small" type="submit">{{ $r['featured'] ? __('learn.unfeature') : __('learn.feature') }}</button></form>
    @if ($r['origin'] === 'community')<form method="post" action="{{ $act('promote') }}" onsubmit="return confirm('{{ __('learn.confirm_promote') }}')">@csrf <button class="btn ghost small" type="submit">{{ __('learn.promote') }}</button></form>@endif
  @endif
  @if ($r['hidden'])<form method="post" action="{{ $act('unhide') }}">@csrf <button class="btn ghost small" type="submit">{{ __('learn.unhide') }}</button></form>
  @else<form method="post" action="{{ $act('hide') }}" class="row">@csrf <input name="reason" placeholder="{{ __('learn.reason') }}" maxlength="300"><button class="btn ghost small danger" type="submit">{{ __('learn.hide') }}</button></form>@endif
</section>
@endif
</div>
@endsection
