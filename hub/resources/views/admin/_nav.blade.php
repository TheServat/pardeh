@php $u = auth()->user(); $on = fn ($p) => request()->is($p) ? 'on' : ''; @endphp
<nav class="subnav" aria-label="Admin">
  <a class="{{ $on('admin') }}" href="{{ url('/admin') }}">Dashboard</a>
  @if ($u->isAdmin())
    <a class="{{ $on('admin/cms/fa*') }}" href="{{ url('/admin/cms/fa') }}">Landing (fa)</a>
    <a class="{{ $on('admin/cms/en*') }}" href="{{ url('/admin/cms/en') }}">Landing (en)</a>
    <a class="{{ $on('admin/settings') }}" href="{{ url('/admin/settings') }}">Settings</a>
    <a class="{{ $on('admin/releases') }}" href="{{ url('/admin/releases') }}">Downloads</a>
    <a class="{{ $on('admin/users') }}" href="{{ url('/admin/users') }}">Users</a>
    <a class="{{ $on('admin/audit') }}" href="{{ url('/admin/audit') }}">Audit log</a>
    <a class="{{ $on('admin/moderation/terms') }}" href="{{ url('/admin/moderation/terms') }}">{{ __('moderation.nav_terms') }}</a>
  @endif
  <a class="{{ $on('admin/avatars*') }}" href="{{ url('/admin/avatars') }}">Avatars</a>
  <a class="{{ $on('admin/content*') }}" href="{{ url('/admin/content') }}">{{ __('moderation.nav_content') }}</a>
  <a class="{{ $on('admin/reports') }}" href="{{ url('/admin/reports') }}">{{ __('moderation.nav_queue') }}</a>
  <a class="{{ $on('admin/roadmaps*') }}" href="{{ url('/admin/roadmaps') }}">Roadmaps</a>
</nav>
