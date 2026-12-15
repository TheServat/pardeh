@extends('layouts.app')
@section('title', 'Roadmap categories · Pisheyar')
@section('wrapclass', 'wide')
@section('head')<link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}"><script defer src="/assets/builder.js?v={{ filemtime(public_path('assets/builder.js')) }}"></script>@endsection
@section('content')
@include('admin._nav')
<div class="bhead"><h1>Roadmap categories</h1><a class="btn ghost small" href="{{ url('/admin/roadmaps') }}">Roadmaps</a></div>
@include('partials.errors')
<div id="cattree" data-save="{{ url('/admin/roadmaps/categories/tree') }}" data-token="{{ $token }}" data-csrf="{{ csrf_token() }}" data-msg-conflict="{{ __('learn.error.conflict') }}">
<div id="live" class="sr" role="status" aria-live="polite"></div>
<div class="panel">
  <p class="muted">Drag a category (or use the arrows, indent and outdent buttons) to reorder or nest it. Categories nest without limit; an unpublished category hides everything below it.</p>
  <ol class="ctree" data-level="0">
    @include('admin.partials.roadmap-category-nodes', ['nodes' => $tree])
  </ol>
</div>
</div>
<form method="post" action="{{ url('/admin/roadmaps/categories') }}" class="panel bform">@csrf
  <h2>New category</h2>
  <div class="two"><label>Name (fa)<input name="name_fa" required maxlength="150" dir="rtl"></label><label>Name (en)<input name="name_en" required maxlength="150" dir="ltr"></label></div>
  <div class="two"><label>Description (fa)<textarea name="description_fa" rows="2" maxlength="1000" dir="rtl"></textarea></label><label>Description (en)<textarea name="description_en" rows="2" maxlength="1000" dir="ltr"></textarea></label></div>
  <div class="three"><label>Parent<select name="parent_id"><option value="">(top level)</option>
    @php $flat = function ($nodes, $d = 0) use (&$flat) { foreach ($nodes as $n) { yield [$n, $d]; yield from $flat($n['children'], $d + 1); } }; @endphp
    @foreach ($flat($tree) as [$n, $d])<option value="{{ $n['id'] }}">{{ str_repeat('— ', $d) }}{{ $n['name_en'] }}</option>@endforeach</select></label>
  <label>Icon (optional name)<input name="icon" maxlength="40"></label><label class="check"><input type="checkbox" name="published" value="1" checked> Published</label></div>
  <button class="btn" type="submit">Create</button>
</form>
@endsection
