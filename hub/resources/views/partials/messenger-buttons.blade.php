@php $msgr = \App\Domain\Messenger\Providers::active(); @endphp
@foreach ($msgr as $p)
  <form method="post" action="{{ url($p === 'telegram' ? '/auth/telegram' : '/auth/bale/start') }}" class="inline-block">@csrf
    <button class="btn ghost" type="submit">{{ __('hub.messenger.continue_with', ['name' => __('hub.messenger.'.$p)]) }}</button>
  </form>
@endforeach
