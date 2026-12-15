<?php

namespace App\Domain\Sync;

/**
 * Hybrid Logical Clock stamps as sortable strings: 15-digit wall-clock milliseconds, a dot, a 5-digit counter.
 * Plain string comparison orders them; ties between devices are broken by device id.
 */
final class Hlc
{
    public const PATTERN = '/^\d{15}\.\d{5}$/';

    public static function valid(string $hlc): bool
    {
        return preg_match(self::PATTERN, $hlc) === 1;
    }

    public static function format(int $wallMs, int $counter = 0): string
    {
        return sprintf('%015d.%05d', $wallMs, $counter);
    }

    public static function wallMs(string $hlc): int
    {
        return (int) substr($hlc, 0, 15);
    }

    /** The next stamp after `$last` (a device's own previous stamp) at wall time `$nowMs`. */
    public static function next(?string $last, int $nowMs): string
    {
        if ($last === null || self::wallMs($last) < $nowMs) {
            return self::format($nowMs);
        }

        return self::format(self::wallMs($last), (int) substr($last, 16) + 1);
    }

    /** True when (hlc, device) is strictly newer than (otherHlc, otherDevice). */
    public static function wins(string $hlc, string $device, string $otherHlc, string $otherDevice): bool
    {
        return [$hlc, $device] > [$otherHlc, $otherDevice];
    }
}
