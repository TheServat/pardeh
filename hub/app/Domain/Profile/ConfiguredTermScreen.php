<?php

namespace App\Domain\Profile;

/** Blocks a name whose uniqueness key contains a configured term (terms are compared by key too, so lookalikes do not slip through). */
final class ConfiguredTermScreen implements TermScreen
{
    public function blocks(string $text): bool
    {
        $key = Username::key($text);
        foreach ((array) config('hub.profile.blocked_terms', []) as $term) {
            $t = Username::key((string) $term);
            if ($t !== '' && str_contains($key, $t)) {
                return true;
            }
        }

        return false;
    }
}
