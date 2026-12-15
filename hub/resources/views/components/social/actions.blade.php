@props(['type', 'id', 'counts', 'liked' => false, 'saved' => false, 'url', 'title' => '', 'viewer' => null, 'commentsUrl' => null])
@php $p = app()->getLocale() === 'en' ? '/en' : ''; @endphp
<div class="actions" role="group" aria-label="{{ $title }}">
  @foreach (['like' => [$liked, $counts['likes'], 'like', 'unlike', 'heart'], 'save' => [$saved, $counts['saves'], 'save', 'unsave', 'bookmark']] as $kind => [$on, $n, $add, $remove, $icon])
    @if ($viewer)
      <form method="post" action="{{ url('/community/mark') }}" data-ajax class="inline">@csrf
        <input type="hidden" name="kind" value="{{ $kind }}"><input type="hidden" name="type" value="{{ $type }}"><input type="hidden" name="id" value="{{ $id }}"><input type="hidden" name="on" value="{{ $on ? 0 : 1 }}">
        <button class="act {{ $on ? 'on' : '' }}" type="submit" aria-pressed="{{ $on ? 'true' : 'false' }}" title="{{ __('community.'.($on ? $remove : $add)) }}"><span aria-hidden="true">{{ $kind === 'like' ? ($on ? '♥' : '♡') : ($on ? '★' : '☆') }}</span><span class="sr-only">{{ __('community.'.($on ? $remove : $add)) }}</span><b data-count>{{ $n }}</b></button>
      </form>
    @else
      <a class="act" href="{{ url('/login') }}" title="{{ __('community.sign_in_to', ['what' => __('community.'.$add)]) }}"><span aria-hidden="true">{{ $kind === 'like' ? '♡' : '☆' }}</span><span class="sr-only">{{ __('community.'.$add) }}</span><b>{{ $n }}</b></a>
    @endif
  @endforeach
  <a class="act" href="{{ $commentsUrl ?? ($p.$url.'#comments') }}"><span aria-hidden="true">💬</span><span class="sr-only">{{ __('community.comments') }}</span><b>{{ $counts['comments'] }}</b></a>
  <x-social.share :url="$p.$url" :title="$title" />
</div>
