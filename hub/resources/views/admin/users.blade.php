@extends('layouts.app')
@section('title', 'Users · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<form method="get" class="row"><input type="text" name="q" value="{{ $q }}" placeholder="Search name or email" dir="ltr"><button class="btn small" type="submit">Search</button></form>
<div class="panel">
@include('partials.errors')
<table class="data"><thead><tr><th>User</th><th>Role</th><th>Reputation</th><th>Status</th></tr></thead><tbody>
@foreach ($users as $u)
  <tr><td>{{ $u->name }} @if ($u->username)<b dir="ltr">{{ '@'.$u->username }}</b>@endif<br><span class="muted" dir="ltr">{{ $u->email ?? ($u->phone ? \App\Domain\Messenger\Phone::mask($u->phone) : '-') }}</span></td>
    <td><form method="post" action="{{ url('/admin/users/'.$u->id.'/role') }}" class="row">@csrf<select name="role">@foreach (['user', 'moderator', 'admin'] as $r)<option value="{{ $r }}" @selected($u->role === $r)>{{ $r }}</option>@endforeach</select><button class="btn ghost small" type="submit">Set</button></form></td>
    <td>{{ $u->reputation }}</td>
    <td>@if ($u->isBanned())<span class="pill">banned</span> @endif
      @unless ($u->isAdmin())<form method="post" action="{{ url('/admin/users/'.$u->id.'/ban') }}" class="inline">@csrf<input type="hidden" name="ban" value="{{ $u->isBanned() ? 0 : 1 }}"><button class="btn ghost small" type="submit">{{ $u->isBanned() ? 'Unban' : 'Ban' }}</button></form>@endunless</td></tr>
@endforeach
</tbody></table>
{{ $users->links() }}
</div>
@endsection
