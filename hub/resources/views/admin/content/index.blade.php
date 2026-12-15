@extends('layouts.app')
@section('title', __('moderation.nav_content').' · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
@include('admin.moderation._flash')
<nav class="subnav" aria-label="{{ __('moderation.nav_content') }}">@foreach (\App\Domain\Moderation\Subjects::TYPES as $t)<a class="{{ $type === $t ? 'on' : '' }}" href="{{ url('/admin/content?type='.$t) }}">{{ __('moderation.type.'.$t) }}</a>@endforeach</nav>
<form method="get" class="row" role="search"><input type="hidden" name="type" value="{{ $type }}">
  <input type="search" name="q" value="{{ $q }}" placeholder="{{ __('moderation.search_ph') }}" aria-label="{{ __('moderation.search') }}" dir="auto">
  <select name="status" aria-label="{{ __('moderation.filter') }}">@foreach (['all', 'visible', 'hidden', 'flagged'] as $s)<option value="{{ $s }}" @selected($status === $s)>{{ __('moderation.filter_status.'.$s) }}</option>@endforeach</select>
  <button class="btn small" type="submit">{{ __('moderation.search') }}</button></form>
<div class="panel">
<form method="post" action="{{ url('/admin/content/bulk') }}" id="bulk">@csrf<input type="hidden" name="type" value="{{ $type }}">
  <div class="row"><label class="check"><input type="checkbox" data-select-all> {{ __('moderation.select_all') }}</label>
    <button class="btn ghost small" name="action" value="hide" type="submit">{{ __('moderation.hide') }}</button>
    <button class="btn ghost small" name="action" value="restore" type="submit">{{ __('moderation.restore') }}</button>
    <button class="btn ghost small" name="action" value="dismiss" type="submit">{{ __('moderation.dismiss') }}</button>
    @if (auth()->user()->isAdmin())<button class="btn danger small" name="action" value="delete" type="submit" formaction="{{ url('/admin/content/bulk-delete') }}">{{ __('moderation.delete') }}</button>@endif</div>
  <table class="data"><thead><tr><th><span class="sr-only">{{ __('moderation.selected') }}</span></th><th>{{ __('moderation.col_item') }}</th><th>{{ __('moderation.col_state') }}</th><th>{{ __('moderation.col_flags') }}</th><th>{{ __('moderation.col_date') }}</th></tr></thead><tbody>
  @forelse ($rows as $r)
    <tr><td><input type="checkbox" name="ids[]" value="{{ $r->id }}" aria-label="#{{ $r->id }}"></td>
      <td><a href="{{ url('/admin/content/'.$type.'/'.$r->id) }}" dir="auto">{{ $r->label }}</a><br><span class="muted small" dir="auto">{{ $r->sub }}@isset($r->author) · {{ $r->author }}@endisset</span></td>
      <td>@if ($r->hidden_at)<span class="pill">{{ __('moderation.hidden') }}</span>@else {{ __('moderation.visible') }}@endif</td>
      <td>{{ $r->open_flags ?: '' }}</td><td dir="ltr">{{ \Illuminate\Support\Str::limit((string) $r->created_at, 10, '') }}</td></tr>
  @empty
    <tr><td colspan="5" class="muted">{{ __('moderation.none') }}</td></tr>
  @endforelse
  </tbody></table>
</form>
{{ $rows->links() }}
</div>
<script src="/assets/moderation.js" defer></script>
@endsection
