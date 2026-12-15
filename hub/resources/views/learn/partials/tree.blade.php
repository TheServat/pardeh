@foreach ($nodes as $n)
  <li>
    <a href="{{ $p }}/learn/c/{{ $n['slug'] }}" @if (($active ?? null) === $n['slug']) aria-current="page" @endif><span>{{ $n['name'] }}</span><small>{{ \App\Domain\Roadmaps\Fmt::digits((string) $n['count'], $lang) }}</small></a>
    @if ($n['children'])<ul>@include('learn.partials.tree', ['nodes' => $n['children'], 'active' => $active ?? null])</ul>@endif
  </li>
@endforeach
