<?php

namespace Tests\Unit;

use App\Social\Period;
use App\Support\Jalali;
use Carbon\CarbonImmutable;
use Tests\TestCase;

class PeriodTest extends TestCase
{
    public function test_jalali_conversion_both_ways(): void
    {
        $this->assertSame([1405, 9, 23], Jalali::fromGregorian(2026, 12, 14));   // 23 Azar 1405
        $this->assertSame([2026, 12, 14], Jalali::toGregorian(1405, 9, 23));
        $this->assertSame([2026, 3, 21], Jalali::toGregorian(1405, 1, 1));        // Nowruz 1405
        $this->assertSame([1404, 12, 29], Jalali::fromGregorian(2026, 3, 20));
    }

    public function test_periods_follow_tehran_time(): void
    {
        config(['social.timezone' => 'Asia/Tehran']);
        $at = CarbonImmutable::parse('2026-12-14 21:00:00', 'UTC');   // already Tuesday 00:30 in Tehran (UTC+3:30)
        $this->assertSame(['2026-12-15', '2026-12-15'], Period::bounds('day', $at));
        $this->assertSame(['2026-12-12', '2026-12-18'], Period::bounds('week', $at));   // Saturday to Friday
        $this->assertSame(['2026-11-22', '2026-12-21'], Period::bounds('month', $at));   // Azar 1405
        $this->assertSame(['2026-12-05', '2026-12-11'], Period::previous('week', $at));
        $this->assertNull(Period::previous('all', $at));
    }
}
