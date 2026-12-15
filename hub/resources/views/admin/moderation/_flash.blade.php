@if (session('mod_error'))<div class="flash err" role="alert">{{ __('moderation.err_'.session('mod_error')) }}</div>@endif
@if (session('mod_bulk'))<div class="flash" role="status">{{ __('moderation.bulk_done', session('mod_bulk')) }}</div>@endif
@include('partials.errors')
