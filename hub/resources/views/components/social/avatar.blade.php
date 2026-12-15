@props(['id', 'name' => '', 'size' => 40, 'v' => 0])
<img class="avatar" src="{{ \App\Social\Avatar::url((int) $id, (int) $v) }}" alt="" width="{{ $size }}" height="{{ $size }}" loading="lazy" decoding="async">
