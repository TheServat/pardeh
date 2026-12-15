<?php

namespace App\Domain\Profile;

/**
 * Port for the moderation check on uploaded avatars (the moderation work can bind an implementation that calls an image
 * moderation model). The verdict decides who may see the image: pending is visible to the uploader only.
 */
interface ImageScreen
{
    public const APPROVED = 'approved';

    public const PENDING = 'pending';

    public const REJECTED = 'rejected';

    /** @param string $webp the re-encoded 256x256 WebP bytes */
    public function review(string $webp): string;
}
