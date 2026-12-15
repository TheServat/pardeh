<?php

namespace App\Support;

/** Opaque keyset cursor: a small JSON tuple, URL-safe base64. */
final class Cursor
{
    /** @param  list<float|int|string>  $values */
    public static function encode(array $values): string
    {
        return rtrim(strtr(base64_encode(json_encode($values, JSON_THROW_ON_ERROR)), '+/', '-_'), '=');
    }

    /** @return list<mixed>|null null when the cursor is malformed */
    public static function decode(?string $cursor): ?array
    {
        if ($cursor === null || $cursor === '' || strlen($cursor) > 200) {
            return null;
        }
        $data = json_decode((string) base64_decode(strtr($cursor, '-_', '+/'), true), true);

        return is_array($data) && array_is_list($data) ? $data : null;
    }
}
