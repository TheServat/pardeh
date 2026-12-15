<?php

namespace App\Social;

use App\Support\Jalali;
use Carbon\CarbonImmutable;

/** Leaderboard periods on Tehran time: calendar day, week (Saturday to Friday), Solar Hijri month, and all time. */
final class Period
{
    public const ALL = ['day', 'week', 'month', 'all'];

    public const ALL_START = '1970-01-01';

    public static function now(): CarbonImmutable
    {
        return CarbonImmutable::now((string) config('social.timezone'));
    }

    /** @return array{0: string, 1: string} first and last Tehran day of the period containing `$at`, as Y-m-d */
    public static function bounds(string $period, ?CarbonImmutable $at = null): array
    {
        $d = ($at ?? self::now())->setTimezone((string) config('social.timezone'))->startOfDay();

        return match ($period) {
            'day' => [$d->toDateString(), $d->toDateString()],
            'week' => [$d->subDays(($d->dayOfWeek + 1) % 7)->toDateString(), $d->subDays(($d->dayOfWeek + 1) % 7)->addDays(6)->toDateString()],
            'month' => self::month($d),
            default => [self::ALL_START, '9999-12-31'],
        };
    }

    /** The period right before the one containing `$at` (null for all time). @return array{0: string, 1: string}|null */
    public static function previous(string $period, ?CarbonImmutable $at = null): ?array
    {
        [$start] = self::bounds($period, $at);

        return $period === 'all' ? null : self::bounds($period, CarbonImmutable::parse($start, (string) config('social.timezone'))->subDay());
    }

    /** @return array{0: string, 1: string} */
    private static function month(CarbonImmutable $d): array
    {
        [$jy, $jm] = Jalali::fromGregorian($d->year, $d->month, $d->day);
        [$sy, $sm, $sd] = Jalali::toGregorian($jy, $jm, 1);
        [$ny, $nm] = $jm === 12 ? [$jy + 1, 1] : [$jy, $jm + 1];
        [$ey, $em, $ed] = Jalali::toGregorian($ny, $nm, 1);
        $start = CarbonImmutable::create($sy, $sm, $sd, 0, 0, 0, (string) config('social.timezone'));
        $end = CarbonImmutable::create($ey, $em, $ed, 0, 0, 0, (string) config('social.timezone'))->subDay();

        return [$start->toDateString(), $end->toDateString()];
    }
}
