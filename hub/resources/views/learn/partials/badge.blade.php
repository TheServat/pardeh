{{-- Origin badge, the same everywhere: Pisheyar mark for official, the author's avatar and name for community. $c = card array. --}}
@if ($c['origin'] === 'official')
  <span class="origin official" title="{{ __('learn.official_hint') }}"><img src="/favicon.svg" alt="" width="16" height="16"><span>{{ __('learn.official') }}</span></span>
@else
  <span class="origin community" title="{{ __('learn.community_hint') }}"><span class="avatar" aria-hidden="true">{{ $c['author']['initial'] ?? '?' }}</span><span>{{ __('learn.community') }}</span></span>
@endif
