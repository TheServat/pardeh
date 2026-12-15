{{-- Curator line: official = Pisheyar team (plus the original author when promoted); community = avatar + name. --}}
<div class="curator">
  @if ($c['origin'] === 'official')
    <span class="avatar oly" aria-hidden="true"><img src="/favicon.svg" alt="" width="22" height="22"></span>
    <span class="who"><strong>{{ __('learn.oly_team') }}</strong>@if ($c['author'])<small>{{ __('learn.originally_by', ['name' => $c['author']['name']]) }}</small>@endif</span>
  @else
    @if ($c['author'] && $c['author']['avatar_url'])<img class="avatar" src="{{ $c['author']['avatar_url'] }}" alt="" width="28" height="28" loading="lazy">
    @else<span class="avatar" aria-hidden="true">{{ $c['author']['initial'] ?? '?' }}</span>@endif
    <span class="who"><strong>{{ $c['author']['name'] ?? __('learn.former_member') }}</strong><small>{{ __('learn.community') }}</small></span>
  @endif
</div>
