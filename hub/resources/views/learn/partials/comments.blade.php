{{-- Comment thread of a roadmap (generic social module), read-only for everybody; the form appears for signed-in visitors (see learn.js). --}}
@isset($comments)<x-social.comments :type="$subject['type']" :id="$subject['id']" :data="$comments" :viewer="null" :lang="$lang" :deferred="true" />@endisset
