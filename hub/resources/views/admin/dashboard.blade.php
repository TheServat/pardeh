@extends('layouts.app')
@section('title', 'Admin · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
<div class="cards">
  @foreach ($stats as $k => $v)<div class="stat"><b>{{ number_format($v) }}</b><span class="muted">{{ str_replace('_', ' ', $k) }}</span></div>@endforeach
</div>
<div class="panel"><h2>Latest release</h2>
  @if ($release)<p>{{ $release['version'] }} · {{ count($release['assets']) }} files</p>@else<p class="muted">No release synced yet.</p>@endif
</div>
@isset($moderation)
<div class="panel"><h2>{{ __('moderation.w_flags') }}</h2>
  <div class="cards">@foreach ([...\App\Domain\Moderation\Rules::FLAG_CATEGORIES] as $c)<a class="stat" href="{{ url('/admin/reports?category='.$c) }}"><b>{{ $moderation['flags'][$c] ?? 0 }}</b><span class="muted">{{ __('moderation.category.'.$c) }}</span></a>@endforeach
    <a class="stat" href="{{ url('/admin/reports') }}"><b>{{ $moderation['reports'] }}</b><span class="muted">{{ __('moderation.w_reports') }}</span></a></div>
  <h2>{{ __('moderation.w_scan') }}</h2>
  @foreach ($moderation['scan'] as $type => $s)<p class="small">{{ __('moderation.type.'.$type) }}: {{ $s['done'] }} / {{ $s['total'] }}</p>
    <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="{{ $s['total'] }}" aria-valuenow="{{ $s['done'] }}"><span style="width: {{ $s['total'] ? round(100 * $s['done'] / $s['total']) : 100 }}%"></span></div>@endforeach
  <h2>{{ __('moderation.w_providers') }}</h2>
  <p class="small">@foreach ($moderation['providers'] as $name => $p){{ $name }}: {{ $p['used'] }}@if ($p['open']) ({{ __('moderation.layer_open') }})@endif &nbsp; @endforeach</p>
  <h2>{{ __('moderation.w_actions') }}</h2>
  @forelse ($moderation['actions'] as $a)<p class="muted small" dir="ltr">{{ $a->created_at }} · {{ $a->actor ?? __('moderation.system') }} · {{ $a->action }} · {{ $a->subject_type }} {{ $a->subject_id }}</p>@empty<p class="muted">{{ __('moderation.none') }}</p>@endforelse
</div>
@endisset
@endsection
