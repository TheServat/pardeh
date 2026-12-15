@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
<section class="sec community">
  <header class="sec-head"><h1>{{ __('community.title') }}</h1><p>{{ __('community.lead') }}</p></header>
  @include('community._head')
  <nav class="tabs" aria-label="{{ __('community.tabs_label') }}">
    @foreach (\App\Social\Feed::TABS as $t)<a href="{{ $p }}/community?tab={{ $t }}{{ $filters['q'] !== '' ? '&q='.urlencode($filters['q']) : '' }}" @if ($tab === $t) aria-current="page" @endif>{{ __('community.tabs.'.$t) }}</a>@endforeach
  </nav>
  <form method="get" class="c-search" role="search"><input type="hidden" name="tab" value="{{ $tab }}">
    <input type="search" name="q" value="{{ $filters['q'] }}" placeholder="{{ __('community.search_ph') }}" aria-label="{{ __('community.search') }}" dir="auto">
    <select name="l" aria-label="{{ __('community.language') }}"><option value="">{{ __('community.all_langs') }}</option>@foreach ($languages as $l)<option value="{{ $l }}" @selected($filters['lang'] === $l)>{{ $l }}</option>@endforeach</select>
    <button class="btn small" type="submit">{{ __('community.search') }}</button>
  </form>
  @if ($tags)<p class="tags" aria-label="{{ __('community.trending') }}">@foreach ($tags as $t)<a href="{{ $p }}/community?q=%23{{ urlencode($t['tag']) }}">#{{ $t['tag'] }}</a>@endforeach</p>@endif
  <div class="feed" id="feed">
    @include('community._cards', ['items' => $data['items']])
  </div>
  @if (! $data['items'])
    <p class="muted empty">{{ $tab === 'following' ? ($viewer ? __('community.empty_following') : __('community.sign_in_to', ['what' => __('community.tabs.following')])) : ($tab === 'top' ? __('community.empty_top') : __('community.empty_feed')) }}</p>
  @endif
  @if ($data['has_more'])<p class="more"><a class="btn ghost" rel="next" data-more href="{{ $p }}/community?tab={{ $tab }}&page={{ $page + 1 }}{{ $filters['q'] !== '' ? '&q='.urlencode($filters['q']) : '' }}{{ $filters['lang'] !== '' ? '&l='.$filters['lang'] : '' }}">{{ __('community.more') }}</a></p>@endif
</section>
@endsection
