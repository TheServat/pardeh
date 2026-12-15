{{-- Kelid puzzle that is always required (guests reporting, new accounts commenting), independent of the admin switch. --}}
<input type="hidden" name="kelid_token" value="">
<kelid-captcha endpoint="{{ url('/kelid/challenge') }}?action={{ $action }}" action="{{ $action }}" theme="dark" locale="{{ app()->getLocale() }}"></kelid-captcha>
<script type="module" src="/assets/kelid.min.js"></script>
<script type="module" src="/assets/captcha.js"></script>
