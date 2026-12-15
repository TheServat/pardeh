<?php

namespace App\Domain\Roadmaps;

/** Display formatting for roadmap pages: compact counts ("1.2k"), durations and Persian digits. */
final class Fmt
{
    public static function digits(string $s, string $lang): string
    {
        return $lang === 'fa' ? strtr($s, ['0' => '۰', '1' => '۱', '2' => '۲', '3' => '۳', '4' => '۴', '5' => '۵', '6' => '۶', '7' => '۷', '8' => '۸', '9' => '۹', '.' => '٫']) : $s;
    }

    public static function count(int $n, string $lang): string
    {
        $out = match (true) {
            $n >= 1_000_000 => rtrim(rtrim(number_format($n / 1_000_000, 1), '0'), '.').($lang === 'fa' ? ' م' : 'M'),
            $n >= 1000 => rtrim(rtrim(number_format($n / 1000, 1), '0'), '.').($lang === 'fa' ? ' هزار' : 'k'),
            default => (string) $n,
        };

        return self::digits($out, $lang);
    }

    public static function duration(?int $seconds, string $lang): string
    {
        if ($seconds === null || $seconds <= 0) {
            return '';
        }
        $h = intdiv($seconds, 3600);
        $m = intdiv($seconds % 3600, 60);
        $out = $h > 0 ? ($lang === 'fa' ? "{$h} ساعت".($m ? " و {$m} دقیقه" : '') : "{$h}h".($m ? " {$m}m" : '')) : ($lang === 'fa' ? max(1, $m).' دقیقه' : max(1, $m).' min');

        return self::digits($out, $lang);
    }

    public static function hours(?float $h, string $lang): string
    {
        if ($h === null) {
            return '';
        }

        return self::digits(rtrim(rtrim(number_format($h, 1), '0'), '.'), $lang).($lang === 'fa' ? ' ساعت' : ' h');
    }
}
