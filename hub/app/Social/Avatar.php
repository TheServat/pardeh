<?php

namespace App\Social;

/**
 * Avatar URLs. The picture itself (preset, approved upload or generated initials) is served by AvatarController at /avatars/{id};
 * the version is `users.avatar_version`, which changes with the picture, so the long cache never shows a stale image.
 * Callers pass the version they already selected with the user row (no extra query per avatar).
 */
final class Avatar
{
    public static function url(int $userId, int $version = 0): string
    {
        return '/avatars/'.$userId.'?v='.$version;
    }
}
