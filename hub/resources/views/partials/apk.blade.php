@php use App\Domain\Releases\DownloadCards; $apk = $android['primary']; @endphp
<div class="apk" data-apk-box>
  @if ($apk)
    <div class="apk-row">
      <a class="btn magnetic" href="{{ $apk['url'] }}" data-apk data-direct="{{ $apk['url'] }}" @if ($apk['mirrored']) download @endif rel="noopener">{!! \App\View\Icons::svg('android', 20) !!}<span>{{ $s['apkCta'] }}</span></a>
      @if ($playUrl !== '')<a class="play-badge" href="{{ $playUrl }}" rel="noopener">{{ $s['playLabel'] }}</a>@endif
    </div>
    <p class="apk-file"><span dir="ltr">{{ $apk['name'] }} · {{ DownloadCards::size($apk['size']) }}</span>@if ($release) · {{ $s['dlVersion'] }} <span dir="ltr">{{ $release['version'] }}</span>@endif</p>
    @if ($android['others'])
      <p class="apk-others">{{ $s['apkOthers'] }}
        @foreach ($android['others'] as $o)<a href="{{ $o['asset']['url'] }}" rel="noopener" @if ($o['asset']['mirrored']) download @endif>{{ $s[$o['label']] }}</a>@if (! $loop->last) · @endif @endforeach
      </p>
    @endif
  @else
    <div class="apk-soon" role="status">
      <strong>{{ $s['apkSoon'] }}</strong>
      <span>{{ $s['apkSoonNote'] }}</span>
    </div>
    @if ($playUrl !== '')<a class="play-badge" href="{{ $playUrl }}" rel="noopener">{{ $s['playLabel'] }}</a>@endif
  @endif
  <p class="apk-note"><strong>{{ $s['apkInstallTitle'] }}.</strong> {{ $s['apkInstall'] }}</p>
</div>
