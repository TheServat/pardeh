<?php

namespace App\Support;

final class Cidr
{
    /** @param  iterable<string>  $ranges */
    public static function contains(iterable $ranges, string $ip): bool
    {
        foreach ($ranges as $range) {
            if (self::match($range, $ip)) {
                return true;
            }
        }

        return false;
    }

    public static function match(string $range, string $ip): bool
    {
        if (! str_contains($range, '/')) {
            return $range === $ip;
        }
        [$net, $bits] = explode('/', $range, 2);
        $a = @inet_pton($ip);
        $b = @inet_pton($net);
        if ($a === false || $b === false || strlen($a) !== strlen($b)) {
            return false;
        }
        $bits = (int) $bits;
        $full = intdiv($bits, 8);
        if ($full > 0 && substr($a, 0, $full) !== substr($b, 0, $full)) {
            return false;
        }
        $rest = $bits % 8;
        if ($rest === 0) {
            return true;
        }
        $mask = (0xFF << (8 - $rest)) & 0xFF;

        return (ord($a[$full]) & $mask) === (ord($b[$full]) & $mask);
    }
}
