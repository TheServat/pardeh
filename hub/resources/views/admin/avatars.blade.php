@extends('layouts.app')
@section('title', 'Avatars · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<div class="panel">
<h1>Pending avatars</h1>
@include('partials.errors')
@forelse ($users as $u)
  <div class="row"><img src="{{ url('/admin/avatars/'.$u->id.'/image') }}" alt="" width="96" height="96" class="avatar">
    <b>{{ $u->name }}</b> <span class="muted" dir="ltr">{{ $u->username }}</span>
    <form method="post" action="{{ url('/admin/avatars/'.$u->id) }}" class="inline">@csrf<input type="hidden" name="action" value="approve"><button class="btn small" type="submit">Approve</button></form>
    <form method="post" action="{{ url('/admin/avatars/'.$u->id) }}" class="inline">@csrf<input type="hidden" name="action" value="reject"><button class="btn danger small" type="submit">Reject</button></form></div>
@empty
  <p class="muted">Nothing is waiting.</p>
@endforelse
</div>
@endsection
