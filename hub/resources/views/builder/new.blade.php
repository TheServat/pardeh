@extends('layouts.app')
@section('title', __('learn.new_roadmap').' · Pisheyar')
@section('head')<link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}">@endsection
@section('content')
@if ($admin)@include('admin._nav')@endif
<h1>{{ __('learn.new_roadmap') }}</h1>
<form method="post" action="{{ url($base) }}" class="panel bform">
  @csrf @include('partials.errors')
  <p class="muted">{{ $admin ? __('learn.new_official_hint') : __('learn.new_community_hint') }}</p>
  <label>{{ __('learn.title_fa') }}<input name="title_fa" value="{{ old('title_fa') }}" maxlength="200" dir="rtl"></label>
  <label>{{ __('learn.title_en') }}<input name="title_en" value="{{ old('title_en') }}" maxlength="200" dir="ltr"></label>
  <label>{{ __('learn.level') }}<select name="level">@foreach (config('roadmaps.levels') as $lv)<option value="{{ $lv }}">{{ __('learn.level_'.$lv) }}</option>@endforeach</select></label>
  <button class="btn" type="submit">{{ __('learn.create') }}</button>
</form>
@endsection
