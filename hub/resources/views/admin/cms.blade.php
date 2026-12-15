@extends('layouts.app')
@section('title', 'Landing '.$lang.' · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<div class="panel">
  <h1>Landing content ({{ $lang }}) @if ($hasDraft)<span class="pill">draft</span>@endif</h1>
  <p class="muted">Edit the JSON, save as a draft, preview it exactly as visitors will see it, then publish. Pages refresh immediately after publishing.</p>
  @include('partials.errors')
  <form method="post" action="{{ url('/admin/cms/'.$lang.'/save') }}" class="stack">@csrf
    <textarea class="code" name="content" spellcheck="false" required>{{ old('content', $json) }}</textarea>
    <div class="row">
      <button class="btn" type="submit">Save draft</button>
      <a class="btn ghost" href="{{ url('/admin/cms/'.$lang.'/preview') }}" target="_blank" rel="noopener">Preview</a>
    </div>
  </form>
  @if ($hasDraft)
  <div class="row">
    <form method="post" action="{{ url('/admin/cms/'.$lang.'/publish') }}" class="inline">@csrf<button class="btn" type="submit">Publish</button></form>
    <form method="post" action="{{ url('/admin/cms/'.$lang.'/discard') }}" class="inline">@csrf<button class="btn ghost" type="submit">Discard draft</button></form>
  </div>
  @endif
</div>
@endsection
