@extends('layouts.app')
@section('title', __('learn.my_roadmaps').' · Pisheyar')
@section('wrapclass', 'wide')
@section('head')<link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}">@endsection
@section('content')
@if ($admin)@include('admin._nav')@endif
<div class="bhead"><h1>{{ $admin ? __('learn.admin_roadmaps') : __('learn.my_roadmaps') }}</h1>
  @if ($admin ? $canEditAll : true)<a class="btn small" href="{{ url($base.'/new') }}">{{ __('learn.new_roadmap') }}</a>@endif
  @if ($admin && $canEditAll)<a class="btn small ghost" href="{{ url('/admin/roadmaps/categories') }}">{{ __('learn.categories') }}</a><a class="btn small ghost" href="{{ url('/admin/roadmaps/synonyms') }}">{{ __('learn.synonyms') }}</a>@endif</div>
@if ($admin)
<form method="get" class="row">
  <input type="search" name="q" value="{{ request('q') }}" placeholder="{{ __('learn.search') }}">
  <select name="origin"><option value="">{{ __('learn.all') }}</option>@foreach (['official', 'community'] as $o)<option value="{{ $o }}" @selected(request('origin') === $o)>{{ __('learn.'.$o) }}</option>@endforeach</select>
  <select name="state"><option value="">{{ __('learn.any_state') }}</option>@foreach (['draft', 'published', 'hidden'] as $o)<option value="{{ $o }}" @selected(request('state') === $o)>{{ __('learn.state_'.$o) }}</option>@endforeach</select>
  <button class="btn ghost small" type="submit">{{ __('learn.filter') }}</button>
</form>
@endif
<div class="panel">
@include('partials.errors')
<table class="data"><thead><tr><th>{{ __('learn.title_col') }}</th><th>{{ __('learn.origin') }}</th><th>{{ __('learn.status') }}</th><th>{{ __('learn.lessons') }}</th><th></th></tr></thead><tbody>
@forelse ($rows as $row)
  @php $c = $cards[$row->id] ?? null; @endphp
  @continue(! $c)
  <tr><td><a href="{{ url($base.'/'.$row->id) }}">{{ $c['title'] ?: '—' }}</a>@if ($c['author'] && $admin)<br><span class="muted">{{ $c['author']['name'] }}</span>@endif</td>
    <td>@include('learn.partials.badge', ['c' => $c])</td>
    <td>@if ($c['hidden'])<span class="pill">{{ __('learn.state_hidden') }}</span>@elseif ($c['published'])<span class="pill">{{ __('learn.state_published') }}</span>@else<span class="muted">{{ __('learn.state_draft') }}</span>@endif @if ($c['featured'])★@endif</td>
    <td>{{ $c['steps'] }}</td>
    <td class="row">
      <a class="btn ghost small" href="{{ url($base.'/'.$row->id.'/preview') }}">{{ __('learn.preview') }}</a>
      @if ($admin)
        <form method="post" action="{{ url($base.'/'.$row->id.'/'.($c['hidden'] ? 'unhide' : 'hide')) }}" class="inline">@csrf<button class="btn ghost small" type="submit">{{ $c['hidden'] ? __('learn.unhide') : __('learn.hide') }}</button></form>
      @endif
    </td></tr>
@empty
  <tr><td colspan="5" class="muted">{{ __('learn.none_yet') }}</td></tr>
@endforelse
</tbody></table>
{{ $rows->links() }}
</div>
@endsection
