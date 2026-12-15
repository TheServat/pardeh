@php use App\Domain\Releases\DownloadCards; @endphp
<div class="oses">
@foreach ($cards as $c)
  <a class="os reveal" data-os="{{ $c['key'] }}" href="{{ $c['asset']['url'] ?? $repo.'/releases' }}" @if ($c['asset']) data-direct="{{ $c['asset']['url'] }}" @endif>
    <span class="os-name">{{ $c['label'] }}</span>
    <span class="os-file">{{ $c['asset'] ? $c['asset']['name'].' · '.DownloadCards::size($c['asset']['size']) : '—' }}</span>
    {!! \App\View\Icons::svg('download', 20) !!}
  </a>
@endforeach
</div>
<p class="dl-note">{{ $release ? $s['dlVersion'].' '.$release['version'] : $s['dlSoon'] }}</p>
<p class="dl-all"><a href="{{ $repo }}/releases" rel="noopener">{!! \App\View\Icons::svg('github', 18) !!} {{ $s['dlAll'] }}</a></p>
