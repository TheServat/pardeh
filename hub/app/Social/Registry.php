<?php

namespace App\Social;

use InvalidArgumentException;

/** The kinds of content registered with the social module. */
final class Registry
{
    /** @var array<string, Attachable> */
    private static array $types = [];

    public static function register(Attachable $type): void
    {
        self::$types[$type->type()] = $type;
    }

    public static function get(string $type): Attachable
    {
        return self::$types[$type] ?? throw new InvalidArgumentException("Unknown social subject type: $type");
    }

    public static function has(string $type): bool
    {
        return isset(self::$types[$type]);
    }

    public static function visible(string $type, int $id): bool
    {
        return self::has($type) && self::get($type)->visible([$id]) !== [];
    }

    /** @return list<string> */
    public static function types(): array
    {
        return array_keys(self::$types);
    }
}
