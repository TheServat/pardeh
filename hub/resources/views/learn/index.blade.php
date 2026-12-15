@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><link rel="stylesheet" href="/assets/learn.css?v={{ filemtime(public_path('assets/learn.css')) }}"><script defer src="/assets/learn.js?v={{ filemtime(public_path('assets/learn.js')) }}"></script>@endsection
@php
    $base = $p.'/learn'.($category ? '/c/'.$category['row']->slug : '');
    $qs = fn (array $over) => '?'.http_build_query(array_filter(array_merge(request()->query(), $over, ['page' => null]), fn ($v) => $v !== null && $v !== '' && $v !== 'all'));
    $tabs = ['popular' => __('learn.tab_popular'), 'new' => __('learn.tab_new'), 'featured' => __('learn.tab_featured')];
@endphp
@section('content')
<section class="learn" data-lang="{{ $lang }}" data-base="{{ $p }}">
  <header class="learn-head">
    @if ($category)
      <nav class="crumbs" aria-label="{{ __('learn.breadcrumb') }}"><a href="{{ $p }}/learn">{{ __('learn.title') }}</a>@foreach ($category['trail'] as $t)<span aria-hidden="true">/</span><a href="{{ $p }}/learn/c/{{ $t['slug'] }}">{{ $t['name'] }}</a>@endforeach</nav>
      <h1>{{ $category['name'] }}</h1>@if ($category['description'])<p>{{ $category['description'] }}</p>@endif
    @else
      <h1>{{ __('learn.title') }}</h1><p>{{ __('learn.lead') }}</p>
    @endif
    <form class="lsearch" role="search" method="get" action="{{ $p }}/learn" data-suggest="{{ $p }}/learn/suggest">
      <label class="sr" for="lq">{{ __('learn.search_label') }}</label>
      <input id="lq" name="q" type="search" value="{{ $q ?? '' }}" placeholder="{{ __('learn.search_ph') }}" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="lsug" aria-autocomplete="list" maxlength="120">
      <button class="btn small" type="submit">{{ __('learn.search') }}</button>
      <ul id="lsug" class="sug" role="listbox" hidden></ul>
    </form>
  </header>

  <div class="learn-grid">
    <aside class="cats" aria-label="{{ __('learn.categories') }}">
      <h2>{{ __('learn.categories') }}</h2>
      <ul>@include('learn.partials.tree', ['nodes' => $tree, 'active' => $category['row']->slug ?? null])</ul>
    </aside>
    <div class="feed">
      @if (! isset($q))
        <div class="toolbar">
          <div class="tabs" role="tablist" aria-label="{{ __('learn.tabs') }}">
            @foreach ($tabs as $k => $label)<a role="tab" class="tab" href="{{ $qs(['tab' => $k]) }}" aria-selected="{{ $o['tab'] === $k ? 'true' : 'false' }}">{{ $label }}</a>@endforeach
            <button type="button" role="tab" class="tab foryou" id="tab-foryou" aria-selected="false" data-endpoint="/learn/me/for-you" hidden>{{ __('learn.tab_foryou') }}</button>
          </div>
          <div class="filters">
            <span class="seg" role="group" aria-label="{{ __('learn.origin') }}">
              @foreach (['all' => __('learn.all'), 'official' => __('learn.official'), 'community' => __('learn.community')] as $k => $label)<a href="{{ $qs(['origin' => $k]) }}" @if ($o['origin'] === $k) aria-current="true" @endif>{{ $label }}</a>@endforeach
            </span>
            <span class="seg" role="group" aria-label="{{ __('learn.level') }}">
              <a href="{{ $qs(['level' => null]) }}" @if (! $o['level']) aria-current="true" @endif>{{ __('learn.any_level') }}</a>
              @foreach (config('roadmaps.levels') as $lv)<a href="{{ $qs(['level' => $lv]) }}" @if ($o['level'] === $lv) aria-current="true" @endif>{{ __('learn.level_'.$lv) }}</a>@endforeach
            </span>
          </div>
        </div>
      @else
        <p class="found" role="status">{{ __('learn.results_for', ['q' => $q, 'n' => \App\Domain\Roadmaps\Fmt::digits((string) $total, $lang)]) }}</p>
        @if (! empty($suggestion))<p class="didyou">{{ __('learn.did_you_mean') }} <a href="{{ $p }}/learn?q={{ urlencode($suggestion) }}"><strong>{{ $suggestion }}</strong></a></p>@endif
        <div class="toolbar"><div class="filters">
          <span class="seg" role="group" aria-label="{{ __('learn.origin') }}">
            @foreach (['all' => __('learn.all'), 'official' => __('learn.official'), 'community' => __('learn.community')] as $k => $label)<a href="{{ $qs(['origin' => $k]) }}" @if ($o['origin'] === $k) aria-current="true" @endif>{{ $label }}</a>@endforeach
          </span>
        </div></div>
      @endif

      <div class="cards" id="feed" aria-live="polite">@include('learn.partials.cards', ['cards' => $cards])</div>

      @if (! empty($related))
        <h2 class="rel-h">{{ __('learn.related') }}</h2>
        <div class="cards">@include('learn.partials.cards', ['cards' => $related])</div>
      @endif

      @if ($pages > 1)
        <nav class="pager" aria-label="{{ __('learn.pages') }}">
          @if ($page > 1)<a rel="prev" href="{{ '?'.http_build_query(array_merge(request()->query(), ['page' => $page - 1])) }}">{{ __('learn.prev') }}</a>@endif
          <span>{{ \App\Domain\Roadmaps\Fmt::digits("$page / $pages", $lang) }}</span>
          @if ($page < $pages)<a rel="next" href="{{ '?'.http_build_query(array_merge(request()->query(), ['page' => $page + 1])) }}">{{ __('learn.next') }}</a>@endif
        </nav>
      @endif

      <p class="make-yours"><a href="{{ url('/learn/my/new') }}" rel="nofollow">{{ __('learn.make_yours') }}</a></p>
    </div>
  </div>
</section>
@endsection
