<?php

namespace App\Domain\Profile;

/**
 * Port for the offensive-terms check on usernames. The moderation work plugs its term lists in by binding another
 * implementation in AppServiceProvider; until then ConfiguredTermScreen reads `hub.profile.blocked_terms`.
 */
interface TermScreen
{
    /** True when the text must not be used as a username. */
    public function blocks(string $text): bool;
}
