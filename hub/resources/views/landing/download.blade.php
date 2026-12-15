@extends('layouts.site')
@section('content')
  <section class="sec download" id="download">
    <header class="sec-head"><h1>{{ $s['downloadTitle'] }}</h1><p>{{ $s['downloadLead'] }}</p></header>
    @include('partials.os-cards')
    <div class="sec narrow android" id="android">
      <h2>{{ $s['mobileTitle'] }}</h2>
      @include('partials.apk')
    </div>
    @if ($release)
      <div class="sec narrow" id="all-files">
        <h2>{{ $lang === 'fa' ? 'همهٔ فایل‌ها' : 'All files' }} · {{ $release['version'] }}</h2>
        @if ($release['published_at'])<p class="dl-note">{{ \Illuminate\Support\Carbon::parse($release['published_at'])->format('Y-m-d') }}</p>@endif
        @foreach ($byPlatform as $platform => $files)
          <h3>{{ ucfirst($platform) }}</h3>
          <ul class="files">
            @foreach ($files as $f)
              <li><a href="{{ $f['url'] }}" rel="noopener">{{ $f['name'] }}</a> <span dir="ltr">{{ \App\Domain\Releases\DownloadCards::size($f['size']) }}</span>
                @if ($f['sha256'])<code dir="ltr" class="sha">SHA256 {{ $f['sha256'] }}</code>@endif</li>
            @endforeach
          </ul>
        @endforeach
      </div>
    @endif
  </section>
@endsection
