@php $c = $item; @endphp
<article class="ccard" id="r{{ $c['id'] }}">
  <header class="ccard-head">
    @if ($c['author'])<a href="{{ $p }}{{ \App\Social\Name::path($c['author']['id'], $c['author']['username']) }}" class="who"><x-social.avatar :id="$c['author']['id']" :v="$c['author']['avatar_version']" :size="40" /><span><b>{{ $c['author']['name'] }}</b><time class="muted" datetime="{{ $c['created_at'] }}">{{ \App\Social\Time::ago($c['created_at'], $lang) }}</time></span></a>
    @else<span class="who"><span><b>Pisheyar</b><time class="muted">{{ \App\Social\Time::ago($c['created_at'], $lang) }}</time></span></span>@endif
    <span class="pill">{{ $c['language'] }}</span><span class="pill">{{ __('community.kind.'.$c['kind']) }}</span>@if ($c['is_default'])<span class="pill hi">{{ __('community.default_badge') }}</span>@endif
  </header>
  <a class="thumb" href="{{ $p }}{{ $c['url'] }}" aria-label="{{ $c['title'] }}">
    @if ($c['thumb'])<img src="{{ $c['thumb'] }}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" width="320" height="180">@else<span class="thumb-ph" aria-hidden="true">▶</span>@endif
  </a>
  <h3><a href="{{ $p }}{{ $c['url'] }}" dir="auto">{{ $c['title'] }}</a></h3>
  @if ($c['preview'])<blockquote class="preview" dir="auto">@foreach ($c['preview'] as $line)<span>{{ $line }}</span>@endforeach</blockquote>@endif
  @if ($c['stars'])<p class="muted small" dir="ltr">★ {{ $c['stars'] }} ({{ $c['stars_count'] }})</p>@endif
  <x-social.actions type="revision" :id="$c['id']" :counts="$c['counts']" :liked="$c['liked']" :saved="$c['saved']" :url="$c['url']" :title="$c['title']" :viewer="$viewer" />
</article>
