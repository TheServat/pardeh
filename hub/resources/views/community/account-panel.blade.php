<div class="panel" id="shared-work">
  <h2>{{ __('community.my_shared') }}</h2>
  <p><a class="btn ghost small" href="{{ url(\App\Social\Name::path(auth()->id(), auth()->user()->username)) }}">{{ __('community.my_profile') }}</a></p>
  <form method="post" action="{{ url('/community/bio') }}" class="stack">@csrf
    <label>{{ __('community.bio') }}<textarea name="bio" maxlength="300" rows="2" dir="auto">{{ old('bio', $shared['bio']) }}</textarea></label><p class="muted small">{{ __('community.bio_hint') }}</p>
    <button class="btn small" type="submit">{{ __('community.save_bio') }}</button></form>
  @if (session('community_error'))<div class="flash err" role="alert">{{ __('community.err_'.session('community_error')) }}</div>@endif
  @forelse ($shared['revisions'] as $r)
    <div class="row"><span class="pill">{{ $r->language }}</span><a href="{{ url('/community/revision/'.$r->id) }}" dir="auto">{{ $r->title }}</a>
      <form method="post" action="{{ url('/community/unshare') }}" class="inline">@csrf<input type="hidden" name="type" value="revision"><input type="hidden" name="id" value="{{ $r->id }}"><button class="btn ghost small" type="submit">{{ __('community.remove') }}</button></form></div>
  @empty @if ($shared['playlists']->isEmpty())<p class="muted">{{ __('community.my_shared_empty') }}</p>@endif @endforelse
  @foreach ($shared['playlists'] as $pl)
    <div class="row"><span class="pill">{{ __('community.playlist') }}</span><a href="{{ url('/community/playlist/'.$pl->id) }}" dir="auto">{{ $pl->title }}</a>
      <form method="post" action="{{ url('/community/unshare') }}" class="inline">@csrf<input type="hidden" name="type" value="playlist"><input type="hidden" name="id" value="{{ $pl->id }}"><button class="btn ghost small" type="submit">{{ __('community.remove') }}</button></form></div>
  @endforeach
  <p class="muted small">{{ __('community.remove_hint') }}</p>
</div>
