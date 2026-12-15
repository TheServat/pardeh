@extends('layouts.app')
@section('title', 'Search synonyms · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<div class="bhead"><h1>Search synonyms</h1><a class="btn ghost small" href="{{ url('/admin/roadmaps') }}">Roadmaps</a></div>
<div class="panel">@include('partials.errors')
  <p class="muted">One group per line: terms that mean the same thing, comma separated, in any language (for example <code dir="ltr">javascript, js, جاوااسکریپت</code>). A search for one term also finds the others. Spelling variants are handled by the normaliser; only add real synonyms.</p>
  <table class="data"><thead><tr><th>Group</th><th>On</th><th></th></tr></thead><tbody>
  @foreach ($rows as $row)
    <tr><td colspan="3"><form method="post" action="{{ url('/admin/roadmaps/synonyms/'.$row->id) }}" class="row">@csrf
      <input name="terms" value="{{ $row->terms }}" class="grow" maxlength="600"><label class="check"><input type="checkbox" name="enabled" value="1" @checked($row->enabled)> on</label><button class="btn ghost small" type="submit">Save</button></form>
      <form method="post" action="{{ url('/admin/roadmaps/synonyms/'.$row->id.'/delete') }}" class="inline">@csrf<button class="chip tiny danger" type="submit">Delete</button></form></td></tr>
  @endforeach
  </tbody></table>
  <form method="post" action="{{ url('/admin/roadmaps/synonyms') }}" class="row">@csrf<input name="terms" required placeholder="term, term, term" class="grow" maxlength="600"><button class="btn small" type="submit">Add group</button></form>
</div>
<details class="panel"><summary>Built-in groups ({{ count($builtin) }} active in total, including yours)</summary>
  <ul>@foreach ($builtin as $g)<li dir="auto">{{ implode(' · ', $g) }}</li>@endforeach</ul></details>
@endsection
