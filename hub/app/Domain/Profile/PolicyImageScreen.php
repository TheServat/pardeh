<?php

namespace App\Domain\Profile;

/** Default policy from `hub.profile.avatar_policy`: "auto" approves at once, "manual" keeps uploads pending until a moderator approves them. */
final class PolicyImageScreen implements ImageScreen
{
    public function review(string $webp): string
    {
        return config('hub.profile.avatar_policy') === 'manual' ? self::PENDING : self::APPROVED;
    }
}
