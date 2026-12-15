{{-- Kelid puzzle, only when the admin switched it on for this action. Self-hosted bundle, no external requests. --}}
@if (\App\Domain\Site\Settings::get('captcha.'.$action))
  <input type="hidden" name="kelid_token" value="">
  <kelid-captcha endpoint="{{ url('/kelid/challenge') }}?action={{ $action }}" action="{{ $action }}" theme="dark" locale="{{ app()->getLocale() }}"></kelid-captcha>
  @error('captcha')<span class="err-text">{{ $message }}</span>@enderror
  <script type="module" src="/assets/kelid.min.js"></script>
  <script type="module" src="/assets/captcha.js"></script>
@endif
