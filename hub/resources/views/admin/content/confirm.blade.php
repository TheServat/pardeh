@extends('layouts.app')
@section('title', __('moderation.confirm_title').' · Pisheyar')
@section('content')
@include('admin._nav')
<div class="panel narrow"><h1>{{ __('moderation.confirm_title') }}</h1>
  @include('partials.errors')
  <p>{{ __('moderation.confirm_body', ['action' => __('moderation.'.$action), 'n' => count($ids), 'type' => __('moderation.type_one.'.$type)]) }}</p>
  <p class="muted" dir="ltr">#{{ implode(', #', array_slice($ids, 0, 30)) }}{{ count($ids) > 30 ? ' …' : '' }}</p>
  <form method="post" action="{{ url($delete ? '/admin/content/bulk-delete' : '/admin/content/bulk') }}" class="stack">@csrf
    <input type="hidden" name="type" value="{{ $type }}"><input type="hidden" name="action" value="{{ $action }}"><input type="hidden" name="confirm" value="1">
    @foreach ($ids as $id)<input type="hidden" name="ids[]" value="{{ $id }}">@endforeach
    @if ($delete)<p class="err-text">{{ __('moderation.delete_warn') }}</p><label>{{ __('moderation.reason') }}<input type="text" name="reason" required maxlength="300" dir="auto" autofocus></label>@endif
    <div class="row"><button class="btn {{ $delete ? 'danger' : '' }}" type="submit">{{ __('moderation.confirm_go') }}</button><a class="btn ghost" href="{{ url('/admin/content?type='.$type) }}">{{ __('moderation.cancel') }}</a></div>
  </form>
</div>
@endsection
