<?php

namespace App\Support;

/**
 * Binary values across SQLite (blob), MySQL (binary/blob) and PostgreSQL (bytea). Strings with arbitrary bytes are
 * bound as streams (PDO::PARAM_LOB), which every driver accepts; PostgreSQL also hands bytea back as a stream.
 */
final class Bin
{
    /** @return resource */
    public static function w(string $bytes)
    {
        $h = fopen('php://memory', 'r+');
        fwrite($h, $bytes);
        rewind($h);

        return $h;
    }

    public static function r(mixed $value): string
    {
        if (is_resource($value)) {
            rewind($value);   // PostgreSQL returns bytea as a stream that the model may be asked to read repeatedly

            return (string) stream_get_contents($value);
        }

        return (string) $value;
    }
}
