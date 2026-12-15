@extends('layouts.site')
@section('head')<link rel="stylesheet" href="/assets/community.css?v={{ filemtime(public_path('assets/community.css')) }}"><script defer src="/assets/community.js?v={{ filemtime(public_path('assets/community.js')) }}"></script>@endsection
@section('content')
<section class="sec community">
  <header class="sec-head"><h1>{{ __('community.leaderboard') }}</h1><p>{{ __('community.lb_lead') }}</p></header>
  @include('community._head')
  <nav class="tabs" aria-label="{{ __('community.leaderboard') }}">@foreach (['day', 'week', 'month', 'all'] as $per)<a href="{{ $p }}/community/leaderboard?period={{ $per }}" @if ($board['period'] === $per) aria-current="page" @endif>{{ __('community.lb_period.'.$per) }}</a>@endforeach</nav>
  @if ($viewer)<p class="you">@if ($board['me'])<b>{{ __('community.lb_you') }}: #{{ $board['me']['rank'] }}</b> · {{ $board['me']['points'] }} {{ __('community.lb_points') }}@else<span class="muted">{{ __('community.lb_you_none') }}</span>@endif</p>@endif
  @if ($board['empty'] || $board['early'])
    <div class="early panel"><h2>{{ __('community.lb_empty_title') }}</h2>@if ($board['empty'])<p class="muted">{{ __('community.lb_empty') }}</p>@endif
      <h3>{{ __('community.lb_how') }}</h3><ul>@foreach (__('community.lb_how_list') as $line)<li>{{ $line }}</li>@endforeach</ul><p class="muted small">{{ __('community.lb_rules') }}</p></div>
  @endif
  @if (! $board['empty'])
  <table class="lb"><caption class="sr-only">{{ __('community.leaderboard') }}</caption><thead><tr><th scope="col">{{ __('community.lb_rank') }}</th><th scope="col">{{ __('community.lb_user') }}</th><th scope="col">{{ __('community.lb_points') }}</th></tr></thead><tbody>
    @foreach ($board['items'] as $row)
      <tr @if ($viewer && $viewer->id === $row['user_id']) class="me" @endif><td>{{ $row['rank'] }}</td>
        <td><a href="{{ $p }}{{ \App\Social\Name::path($row['user_id'], $row['username']) }}"><x-social.avatar :id="$row['user_id']" :v="$row['avatar_version']" :size="32" /> <span dir="auto">{{ $row['name'] }}</span></a></td>
        <td title="{{ __('community.lb_breakdown', ['s' => $row['breakdown']['subtitles'], 'r' => $row['breakdown']['roadmaps'], 't' => $row['breakdown']['stars']]) }}"><b>{{ $row['points'] }}</b>
          @if ($row['trend'])<span class="trend {{ $row['trend'] }}" title="{{ __('community.trend_'.$row['trend']) }}"><span aria-hidden="true">{{ ['up' => '▲', 'down' => '▼', 'same' => '–', 'new' => '★'][$row['trend']] }}</span><span class="sr-only">{{ __('community.trend_'.$row['trend']) }}</span></span>@endif
          <span class="muted small break">{{ __('community.lb_breakdown', ['s' => $row['breakdown']['subtitles'], 'r' => $row['breakdown']['roadmaps'], 't' => $row['breakdown']['stars']]) }}</span></td></tr>
    @endforeach
  </tbody></table>
  @endif
</section>
@endsection
