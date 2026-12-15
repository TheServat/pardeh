<?php

namespace App\Social;

use Illuminate\Support\Carbon;

/** Relative times ("3 hours ago", "۳ ساعت پیش") for cards and comments. */
final class Time
{
    public static function ago(mixed $timestamp, string $lang): string
    {
        $t = Carbon::parse((string) $timestamp);

        return $t->diffInSeconds(now(), true) < 45 ? __('community.just_now') : $t->locale($lang === 'en' ? 'en' : 'fa')->diffForHumans(['parts' => 1, 'short' => false]);
    }
}
