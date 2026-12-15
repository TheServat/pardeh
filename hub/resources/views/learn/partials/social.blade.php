{{-- Reactions of a roadmap (generic social module). Counts are rendered for everybody (the page is cacheable); learn.js marks the
     visitor's own likes and saves and sends the clicks to /community/mark. Without it the buttons lead to the sign-in page. --}}
@php $n = $subject['counts']; @endphp
<div class="actions" role="group" data-social data-type="{{ $subject['type'] }}" data-id="{{ $subject['id'] }}">
  @foreach (['like' => ['♡', $n['likes']], 'save' => ['☆', $n['saves']]] as $kind => [$icon, $count])
    <a class="act" href="{{ url('/login') }}" role="button" data-mark="{{ $kind }}" aria-pressed="false" title="{{ __('community.'.$kind) }}"><span aria-hidden="true" data-icon>{{ $icon }}</span><span class="sr-only">{{ __('community.'.$kind) }}</span><b data-count>{{ $count }}</b></a>
  @endforeach
  @if (! empty($subject['url']))<a class="act" href="{{ $p ?? '' }}{{ $subject['url'] }}#comments"><span aria-hidden="true">💬</span><span class="sr-only">{{ __('community.comments') }}</span><b>{{ $n['comments'] }}</b></a>@endif
</div>
