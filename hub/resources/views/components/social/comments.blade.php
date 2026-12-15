@props(['type', 'id', 'data', 'viewer' => null, 'lang' => 'fa', 'deferred' => false])
@php $p = $lang === 'en' ? '/en' : ''; $newbie = $viewer && $viewer->created_at?->gt(now()->subDays((int) config('social.new_account_days'))) && $viewer->reputation < 5; @endphp
<section class="comments" id="comments" aria-labelledby="comments-h">
  <h2 id="comments-h">{{ __('community.comments_title') }}</h2>
  @if (session('community_error'))<div class="flash err" role="alert">{{ __('community.err_'.session('community_error')) }}</div>@endif
  @if ($viewer)
    <form method="post" action="{{ url('/community/comment') }}" class="stack comment-form">@csrf
      <input type="hidden" name="type" value="{{ $type }}"><input type="hidden" name="id" value="{{ $id }}">
      <label class="sr-only" for="c-body">{{ __('community.comment_ph') }}</label>
      <textarea id="c-body" name="body" required maxlength="1000" rows="3" placeholder="{{ __('community.comment_ph') }}" dir="auto"></textarea>
      @if ($newbie)@include('partials.captcha-force', ['action' => 'comment'])@endif
      <button class="btn small" type="submit">{{ __('community.comment_send') }}</button>
    </form>
  @else
    @if ($deferred)
      {{-- Cacheable page without a session: learn.js fills the CSRF token and reveals this form for signed-in visitors. --}}
      <form method="post" action="{{ url('/community/comment') }}" class="stack comment-form" data-comment-form hidden><input type="hidden" name="_token" value="">
        <input type="hidden" name="type" value="{{ $type }}"><input type="hidden" name="id" value="{{ $id }}">
        <label class="sr-only" for="c-body">{{ __('community.comment_ph') }}</label>
        <textarea id="c-body" name="body" required maxlength="1000" rows="3" placeholder="{{ __('community.comment_ph') }}" dir="auto"></textarea>
        <button class="btn small" type="submit">{{ __('community.comment_send') }}</button>
      </form>
    @endif
    <p @if ($deferred) data-signin @endif><a class="btn ghost small" href="{{ url('/login') }}">{{ __('community.sign_in_to', ['what' => __('community.comment_send')]) }}</a></p>
  @endif
  @forelse ($data['items'] as $row)
    @php $c = $row['c']; @endphp
    <article class="comment" id="comment-{{ $c->id }}">
      <header><x-social.avatar :id="$c->user_id" :name="$c->name" :v="$c->avatar_version" :size="32" /><a href="{{ $p }}{{ \App\Social\Name::path($c->user_id, $c->username) }}">{{ $c->name }}</a> <time class="muted" datetime="{{ $c->created_at }}">{{ \App\Social\Time::ago($c->created_at, $lang) }}</time>@if ($c->edited_at) <span class="muted">· {{ __('community.edited') }}</span>@endif</header>
      @if ($c->deleted_at)<p class="muted">{{ __('community.deleted_comment') }}</p>@else<p class="body" dir="auto">{{ $c->body }}</p>
        @include('community._comment-actions', ['c' => $c, 'viewer' => $viewer, 'type' => $type, 'id' => $id, 'top' => true])@endif
      @foreach ($row['replies'] as $r)
        <article class="comment reply" id="comment-{{ $r->id }}">
          <header><x-social.avatar :id="$r->user_id" :name="$r->name" :v="$r->avatar_version" :size="28" /><a href="{{ $p }}{{ \App\Social\Name::path($r->user_id, $r->username) }}">{{ $r->name }}</a> <time class="muted" datetime="{{ $r->created_at }}">{{ \App\Social\Time::ago($r->created_at, $lang) }}</time>@if ($r->edited_at) <span class="muted">· {{ __('community.edited') }}</span>@endif</header>
          <p class="body" dir="auto">{{ $r->body }}</p>
          @include('community._comment-actions', ['c' => $r, 'viewer' => $viewer, 'type' => $type, 'id' => $id, 'top' => false])
        </article>
      @endforeach
    </article>
  @empty
    <p class="muted">{{ __('community.no_comments') }}</p>
  @endforelse
  @if ($data['has_more'])<p><a class="btn ghost small" href="?cpage={{ (int) request()->query('cpage', 1) + 1 }}#comments">{{ __('community.more') }}</a></p>@endif
</section>
