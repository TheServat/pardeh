@extends('layouts.app')
@section('title', 'Audit log · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<div class="panel"><h2>Audit log</h2>
<table class="data"><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Subject</th><th>Change</th></tr></thead><tbody>
@foreach ($rows as $r)
  <tr><td dir="ltr">{{ $r->created_at }}</td><td dir="ltr">{{ $r->actor_email ?? $r->actor_name ?? '-' }}</td><td>{{ $r->action }}</td><td>{{ $r->subject_type }} {{ $r->subject_id }}</td>
    <td dir="ltr"><code class="k">{{ \Illuminate\Support\Str::limit((string) ($r->before ?? ''), 80) }}</code> &rarr; <code class="k">{{ \Illuminate\Support\Str::limit((string) ($r->after ?? ''), 80) }}</code> {{ $r->note }}</td></tr>
@endforeach
</tbody></table></div>
@endsection
