@php
    $u = \App\Domain\Site\Seo::url($lang, '/learn/'.$slug);
    $t = rawurlencode($text); $e = rawurlencode($u);
@endphp
<div class="share" role="group" aria-label="{{ __('learn.share') }}">
  <button type="button" class="chip" data-copy="{{ $u }}" data-done="{{ __('learn.copied') }}">{!! \App\View\Icons::svg('link', 16) !!}<span>{{ __('learn.copy_link') }}</span></button>
  <a class="chip" href="https://t.me/share/url?url={{ $e }}&amp;text={{ $t }}" rel="noopener nofollow" target="_blank">Telegram</a>
  <a class="chip" href="https://wa.me/?text={{ $t }}%20{{ $e }}" rel="noopener nofollow" target="_blank">WhatsApp</a>
  <a class="chip" href="https://twitter.com/intent/tweet?url={{ $e }}&amp;text={{ $t }}" rel="noopener nofollow" target="_blank">X</a>
</div>
