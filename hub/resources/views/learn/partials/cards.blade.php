@foreach ($cards as $c)@include('learn.partials.card', ['c' => $c])@endforeach
@if (count($cards) === 0)<p class="empty">{{ __('learn.none') }}</p>@endif
