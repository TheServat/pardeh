@foreach ($nodes as $n)
  <li class="cnode" data-id="{{ $n['id'] }}" draggable="true">
    <div class="cnode-head"><span class="grip" aria-hidden="true">⋮⋮</span>
      <details class="grow"><summary><b>{{ $n['name_en'] }}</b> / <span dir="rtl">{{ $n['name_fa'] }}</span> <small class="muted">{{ $n['slug'] }} · {{ $n['count'] }} roadmaps @unless ($n['published']) · <span class="pill">draft</span>@endunless</small></summary>
        <form method="post" action="{{ url('/admin/roadmaps/categories/'.$n['id']) }}" class="bform">@csrf <input type="hidden" name="v" value="{{ $n['version'] }}">
          <div class="two"><label>Name (fa)<input name="name_fa" value="{{ $n['name_fa'] }}" required maxlength="150" dir="rtl"></label><label>Name (en)<input name="name_en" value="{{ $n['name_en'] }}" required maxlength="150" dir="ltr"></label></div>
          <div class="two"><label>Description (fa)<textarea name="description_fa" rows="2" maxlength="1000" dir="rtl">{{ $n['description_fa'] }}</textarea></label>
          <label>Description (en)<textarea name="description_en" rows="2" maxlength="1000" dir="ltr">{{ $n['description_en'] }}</textarea></label></div>
          <label>Icon<input name="icon" value="{{ $n['icon'] }}" maxlength="40"></label><label class="check"><input type="checkbox" name="published" value="1" @checked($n['published'])> Published</label>
          <button class="btn small" type="submit">Save</button></form>
        <form method="post" action="{{ url('/admin/roadmaps/categories/'.$n['id'].'/delete') }}" class="inline" onsubmit="return confirm('Delete this category? Its roadmaps stay, uncategorised.')">@csrf<button class="chip tiny danger" type="submit">Delete</button></form>
      </details>
      <span class="mv"><button type="button" class="chip tiny" data-cmove="up" aria-label="Move up">↑</button><button type="button" class="chip tiny" data-cmove="down" aria-label="Move down">↓</button><button type="button" class="chip tiny" data-cmove="in" aria-label="Make child of the previous category">→</button><button type="button" class="chip tiny" data-cmove="out" aria-label="Move out one level">←</button></span>
    </div>
    <ol class="ctree">@if ($n['children'])@include('admin.partials.roadmap-category-nodes', ['nodes' => $n['children']])@endif</ol>
  </li>
@endforeach
