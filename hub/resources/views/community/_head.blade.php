@push('community-head')
@endpush
<div class="c-bar">
  <nav class="c-links" aria-label="{{ __('community.title') }}">
    <a href="{{ $p }}/community" @if (($meta['path'] ?? '') === '/community') aria-current="page" @endif>{{ __('community.title') }}</a>
    <a href="{{ $p }}/community/leaderboard" @if (($meta['path'] ?? '') === '/community/leaderboard') aria-current="page" @endif>{{ __('community.leaderboard') }}</a>
    @if ($viewer)<a href="{{ $p }}/community/saved">{{ __('community.saved') }}</a>
      <a href="{{ $p }}/community/notifications" class="bell" aria-label="{{ __('community.notifications') }}">🔔@if ($unread)<b class="badge">{{ $unread > 99 ? '99+' : $unread }}</b>@endif</a>
      <a href="{{ $p }}{{ \App\Social\Name::path($viewer->id, $viewer->username) }}"><x-social.avatar :id="$viewer->id" :v="$viewer->avatar_version" :size="26" /> <span class="sr-only">{{ $viewer->username ?? $viewer->name }}</span></a>
    @else<a href="{{ url('/login') }}">{{ __('community.sign_in') }}</a>@endif
  </nav>
</div>
@if (session('community_error'))<div class="flash err" role="alert">{{ __('community.err_'.session('community_error')) }}</div>@endif
@if (session('community_reported'))<div class="flash" role="status">{{ __('community.report_thanks') }}</div>@endif
@if (session('community_ok'))<div class="flash" role="status">{{ __('community.ok') }}</div>@endif
