@extends('layouts.app')
@section('title', 'Downloads · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<div class="panel">
  <form method="post" action="{{ url('/admin/releases/sync') }}">@csrf<button class="btn" type="submit">Sync from GitHub now</button></form>
</div>
@foreach ($releases as $r)
<div class="panel">
  <div class="row"><h2 dir="ltr">{{ $r->tag }}</h2>@if ($r->pinned)<span class="pill">pinned</span>@endif @if ($r->hidden)<span class="pill">hidden</span>@endif @if ($r->prerelease)<span class="pill">pre-release</span>@endif
    @foreach (['pinned' => $r->pinned ? 'Unpin' : 'Pin', 'hidden' => $r->hidden ? 'Show' : 'Hide'] as $flag => $label)
      <form method="post" action="{{ url('/admin/releases/'.$r->id.'/flag') }}" class="inline">@csrf<input type="hidden" name="flag" value="{{ $flag }}"><button class="btn ghost small" type="submit">{{ $label }}</button></form>
    @endforeach</div>
  <table class="data"><thead><tr><th>File</th><th>Platform</th><th>Size</th><th>Visible</th><th>Mirror</th></tr></thead><tbody>
  @foreach ($assets[$r->id] ?? [] as $a)
    <tr><td dir="ltr">{{ $a->name }}</td><td>{{ $a->platform }} {{ $a->arch }}</td><td>{{ \App\Domain\Releases\DownloadCards::size((int) $a->size) }}</td>
      @foreach (['visible' => $a->visible, 'mirror' => $a->mirror] as $flag => $on)
        <td><form method="post" action="{{ url('/admin/assets/'.$a->id.'/flag') }}" class="inline">@csrf<input type="hidden" name="flag" value="{{ $flag }}"><button class="btn ghost small" type="submit">{{ $on ? 'On' : 'Off' }}</button></form></td>
      @endforeach</tr>
  @endforeach
  </tbody></table>
</div>
@endforeach
@endsection
