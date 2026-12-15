@extends('layouts.app')
@section('title', __('moderation.type_one.'.$type).' #'.$id.' · Pisheyar')
@section('wrapclass', 'wide')
@section('content')
@include('admin._nav')
@include('admin.moderation._flash')
<div class="panel">
  <p><a href="{{ url('/admin/content?type='.$type) }}">&larr; {{ __('moderation.type.'.$type) }}</a></p>
  <h1 dir="auto">{{ __('moderation.type_one.'.$type) }} #{{ $id }}
    @if ($hidden)<span class="pill">{{ __('moderation.hidden') }}</span>@endif</h1>
  @switch($type)
    @case('video')<p dir="auto"><b>{{ $video->title }}</b> · {{ $video->channel }}</p><p class="muted">{{ $revisions->count() }} {{ __('moderation.revisions') }} · {{ $tracks->count() }} {{ __('moderation.tracks') }}</p>
      @if ($yt)<p class="muted" dir="ltr">YouTube: category {{ $yt['category_id'] }}@if ($yt['age_restricted']), age restricted @endif @if ($yt['made_for_kids'])), made for kids @endif</p>@endif
      <ul>@foreach ($revisions as $r)<li><a href="{{ url('/admin/content/revision/'.$r->id) }}">#{{ $r->id }}</a> {{ $tracks[$r->track_id]->language }} · {{ $r->author }} @if ($r->hidden_at)<span class="pill">{{ __('moderation.hidden') }}</span>@endif</li>@endforeach</ul>
      @break
    @case('revision')<p dir="auto"><a href="{{ url('/admin/content/video/'.$video->id) }}">{{ $video->title }}</a> · {{ $track->language }} · {{ __('moderation.author') }}: {{ $author ?? '-' }}</p>
      <h2>{{ __('moderation.preview') }}</h2>
      @if ($cues)<ol class="cues">@foreach ($cues as [$start, $end, $text])<li><span class="muted" dir="ltr">{{ \App\Domain\Content\CueFormat::time($start) }}</span> <span dir="auto">{{ $plain($text) }}</span></li>@endforeach</ol>@else<pre dir="auto" class="plain">{{ $text }}</pre>@endif
      @break
    @case('playlist')<p dir="auto"><b>{{ $playlist->title }}</b> · {{ $playlist->author }}</p><p dir="auto">{{ $playlist->description }}</p><ol>@foreach ($items as $it)<li dir="auto">{{ $it->title }}</li>@endforeach</ol>@break
    @case('roadmap')<p dir="auto"><a href="{{ url('/learn/'.$roadmap->slug) }}"><b>{{ $roadmap->title_en ?: $roadmap->title_fa }}</b></a> · {{ $roadmap->origin }} · {{ $roadmap->author ?? 'Pisheyar' }} · {{ $steps }}</p><p dir="auto">{{ $roadmap->summary_en ?: $roadmap->summary_fa }}</p>@break
    @case('comment')<p dir="auto"><b>{{ $comment->author }}</b> · {{ $comment->subject_type }} #{{ $comment->subject_id }}</p><p dir="auto">{{ $comment->body }}</p>@break
    @default<p dir="auto"><b>{{ $user->name }}</b> · {{ $user->reputation }} · {{ $counts['revisions'] }} {{ __('moderation.revisions') }} · {{ $counts['playlists'] }} {{ __('moderation.type.playlist') }}</p>
  @endswitch
  <div class="row">
    @php $base = url('/admin/content/'.$type.'/'.$id); @endphp
    <form method="post" action="{{ $base.'/'.($hidden ? 'restore' : 'hide') }}" class="inline">@csrf<input type="hidden" name="expected_hidden" value="{{ (int) $hidden }}"><button class="btn small" type="submit">{{ __($hidden ? 'moderation.restore' : 'moderation.hide') }}</button></form>
    <form method="post" action="{{ $base.'/dismiss' }}" class="inline">@csrf<button class="btn ghost small" type="submit">{{ __('moderation.dismiss') }}</button></form>
    @if (auth()->user()->isAdmin() && $type !== 'profile')
      <form method="post" action="{{ $base.'/delete' }}" class="inline row">@csrf<input type="text" name="reason" required maxlength="300" placeholder="{{ __('moderation.reason') }}" aria-label="{{ __('moderation.reason') }}"><button class="btn danger small" type="submit">{{ __('moderation.delete') }}</button></form>
    @endif
    @if (auth()->user()->isAdmin() && $uploader_id)<form method="post" action="{{ url('/admin/moderation/ban') }}" class="inline">@csrf<input type="hidden" name="user_id" value="{{ $uploader_id }}"><button class="btn ghost small" type="submit">{{ __('moderation.ban') }}</button></form>@endif
  </div>
</div>
<div class="panel"><h2>{{ __('moderation.flags') }}</h2>
  @forelse ($flags as $f)<p class="small"><span class="pill">{{ __('moderation.status.'.$f->status) }}</span> {{ __('moderation.category.'.$f->category) }} · {{ __('moderation.source.'.$f->source) }} · {{ number_format($f->score, 2) }} <span class="muted" dir="ltr">{{ $f->model }}</span>
    @foreach (($f->evidence['matches'] ?? []) as $m)<code dir="auto">{{ $m['term'] }}</code> @endforeach</p>@empty<p class="muted">{{ __('moderation.none') }}</p>@endforelse
  <h2>{{ __('moderation.reports') }}</h2>
  @forelse ($reports as $r)<p class="small"><span class="pill">{{ __('moderation.status.'.($r->status === 'actioned' ? 'confirmed' : $r->status)) }}</span> {{ __('moderation.reasons.'.$r->reason) }} <span dir="auto">{{ $r->note }}</span></p>@empty<p class="muted">{{ __('moderation.none') }}</p>@endforelse
  <h2>{{ __('moderation.audit') }}</h2>
  @foreach ($history as $h)<p class="muted small" dir="ltr">{{ $h->created_at }} · {{ $h->actor ?? __('moderation.system') }} · {{ $h->action }} {{ $h->note }}</p>@endforeach
</div>
@endsection
