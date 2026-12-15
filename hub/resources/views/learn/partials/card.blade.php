@php $url = $p.'/learn/'.$c['slug']; @endphp
<article class="rcard" data-id="{{ $c['id'] }}">
  <a class="cover" href="{{ $url }}" tabindex="-1" aria-hidden="true">
    @if ($c['cover'])<img src="{{ $c['cover'] }}" alt="" loading="lazy" width="480" height="270">@else<span class="ph"></span>@endif
    <span class="lvl lvl-{{ $c['level'] }}">{{ __('learn.level_'.$c['level']) }}</span>
    <span class="ring" data-ring="{{ $c['id'] }}" hidden><svg viewBox="0 0 36 36" aria-hidden="true"><circle class="bg" cx="18" cy="18" r="15.9"/><circle class="fg" cx="18" cy="18" r="15.9"/></svg><b></b></span>
  </a>
  <div class="body">
    <div class="row-top">@include('learn.partials.badge', ['c' => $c])@if ($c['featured'])<span class="star" title="{{ __('learn.featured') }}">★ {{ __('learn.featured') }}</span>@endif</div>
    <h3><a href="{{ $url }}">{{ $c['title'] }}</a></h3>
    @if ($c['summary'])<p class="sum">{{ \Illuminate\Support\Str::limit($c['summary'], 130) }}</p>@endif
    @include('learn.partials.author', ['c' => $c])
    <ul class="meta">
      @if ($c['category'])<li><a href="{{ $p }}/learn/c/{{ $c['category']['slug'] }}">{{ $c['category']['name'] }}</a></li>@endif
      <li>{{ \App\Domain\Roadmaps\Fmt::digits((string) $c['steps'], $lang) }} {{ __('learn.lessons') }}</li>
      @if ($c['hours'] !== null)<li>{{ \App\Domain\Roadmaps\Fmt::hours($c['hours'], $lang) }}</li>@endif
      <li class="learners" title="{{ __('learn.learners') }}">{{ \App\Domain\Roadmaps\Fmt::count($c['learners'], $lang) }} {{ __('learn.learning') }}</li>
    </ul>
    <div class="foot">
      @include('learn.partials.social', ['subject' => $c['social'], 'compact' => true])
      <button type="button" class="chip icon" data-copy="{{ \App\Domain\Site\Seo::url($lang, '/learn/'.$c['slug']) }}" data-done="{{ __('learn.copied') }}" aria-label="{{ __('learn.copy_link') }}">{!! \App\View\Icons::svg('link', 16) !!}</button>
    </div>
  </div>
</article>
