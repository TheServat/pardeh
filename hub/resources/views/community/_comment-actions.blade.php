<div class="comment-actions">
  @if ($viewer && $top)
    <details class="inline-details"><summary class="act">{{ __('community.reply') }}</summary>
      <form method="post" action="{{ url('/community/comment') }}" class="stack">@csrf<input type="hidden" name="type" value="{{ $type }}"><input type="hidden" name="id" value="{{ $id }}"><input type="hidden" name="parent_id" value="{{ $c->id }}">
        <textarea name="body" required maxlength="1000" rows="2" dir="auto" aria-label="{{ __('community.reply') }}"></textarea><button class="btn small" type="submit">{{ __('community.comment_send') }}</button></form></details>
  @endif
  @if ($viewer && $viewer->id === (int) $c->user_id)
    <details class="inline-details"><summary class="act">{{ __('community.edit') }}</summary>
      <form method="post" action="{{ url('/community/comment/'.$c->id.'/edit') }}" class="stack">@csrf<textarea name="body" required maxlength="1000" rows="2" dir="auto" aria-label="{{ __('community.edit') }}">{{ $c->body }}</textarea><button class="btn small" type="submit">{{ __('community.save_bio') }}</button></form></details>
    <form method="post" action="{{ url('/community/comment/'.$c->id.'/delete') }}" class="inline">@csrf<button class="act" type="submit">{{ __('community.delete') }}</button></form>
  @elseif ($viewer)
    <x-social.report type="comment" :id="$c->id" :viewer="$viewer" />
  @endif
</div>
