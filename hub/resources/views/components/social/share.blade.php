@props(['url', 'title' => ''])
@php $abs = \App\Domain\Site\Seo::base().$url; $q = rawurlencode($abs); $t = rawurlencode($title); @endphp
<details class="share">
  <summary class="act" aria-label="{{ __('community.share') }}">{!! \App\View\Icons::svg('globe', 18) !!}<span>{{ __('community.share') }}</span></summary>
  <div class="share-menu">
    <button type="button" data-copy="{{ $abs }}" data-done="{{ __('community.copied') }}">{{ __('community.copy_link') }}</button>
    <a href="https://t.me/share/url?url={{ $q }}&text={{ $t }}" rel="noopener nofollow" target="_blank">{{ __('community.share_telegram') }}</a>
    <a href="https://wa.me/?text={{ $t }}%20{{ $q }}" rel="noopener nofollow" target="_blank">{{ __('community.share_whatsapp') }}</a>
    <a href="https://twitter.com/intent/tweet?url={{ $q }}&text={{ $t }}" rel="noopener nofollow" target="_blank">{{ __('community.share_x') }}</a>
  </div>
</details>
