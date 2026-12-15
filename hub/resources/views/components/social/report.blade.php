@props(['type', 'id', 'viewer' => null, 'compact' => false])
<details class="report" id="report-{{ $type }}-{{ $id }}">
  <summary class="act">{{ __('community.report') }}</summary>
  <form method="post" action="{{ url('/community/report') }}" class="stack">@csrf
    <input type="hidden" name="type" value="{{ $type }}"><input type="hidden" name="id" value="{{ $id }}">
    <label>{{ __('community.report_reason') }}
      <select name="reason" required>@foreach (\App\Domain\Moderation\ReportService::REASONS as $r)@if ($r !== 'offensive')<option value="{{ $r }}">{{ __('community.reasons.'.$r) }}</option>@endif @endforeach</select></label>
    <label>{{ __('community.report_note') }}<textarea name="note" maxlength="500" rows="2"></textarea></label>
    @unless ($viewer)@include('partials.captcha-force', ['action' => 'report'])@endunless
    <button class="btn small" type="submit">{{ __('community.report_send') }}</button>
  </form>
</details>
