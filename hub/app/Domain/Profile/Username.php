<?php

namespace App\Domain\Profile;

/** Shape rules and the uniqueness key of usernames. */
final class Username
{
    public const MIN = 3;

    public const MAX = 20;

    /** Names (compared by key, so "0ly" and "o.l.y" are covered too) nobody may take: roles, brand and the site's own routes. */
    private const RESERVED = [
        'admin', 'administrator', 'oly', 'support', 'moderator', 'mod', 'root', 'api', 'www', 'help', 'system', 'official', 'team', 'staff', 'security',
        'null', 'undefined', 'anonymous', 'deleted', 'hub', 'pardeh', 'owner',
        'login', 'logout', 'register', 'account', 'device', 'download', 'dl', 'auth', 'kelid', 'email', 'verify', 'forgot', 'password', 'reset',
        'robots', 'sitemap', 'llms', 'up', 'assets', 'settings', 'audit', 'users', 'user', 'releases', 'cms', 'reports', 'en', 'fa', 'me', 'profile', 'avatar', 'avatars',
    ];

    /** Latin letter first, then letters, digits, "_" and "."; no two separators in a row (covers ".." and "__"). */
    public static function valid(string $name): bool
    {
        return preg_match('/^[A-Za-z][A-Za-z0-9_.]{2,19}$/', $name) === 1 && preg_match('/[._]{2}/', $name) !== 1;
    }

    /**
     * Case-insensitive uniqueness key: lowercase, "." and "_" dropped, and lookalikes collapsed ("0" is "o"; "1" and "i" are "l"),
     * so "John_Doe", "john.doe" and "j0hndoe" are one name.
     */
    public static function key(string $name): string
    {
        return strtr(strtolower(str_replace(['.', '_'], '', $name)), ['0' => 'o', '1' => 'l', 'i' => 'l']);
    }

    public static function reserved(string $name): bool
    {
        static $keys = null;
        $keys ??= array_flip(array_map(self::key(...), self::RESERVED));

        return isset($keys[self::key($name)]);
    }
}
