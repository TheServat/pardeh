<?php

namespace App\Domain\Messenger;

/**
 * The one place phone numbers are normalised, for every messenger and every lookup or write (the users.phone unique
 * index holds the normalised value, and the User model runs every assignment through here).
 *
 * Rules: Persian and Arabic-Indic digits become ASCII; spaces, dashes, dots, brackets and every invisible format or
 * separator character (LRM, RLM, ZWNJ, ZWJ, NBSP, BOM...) are dropped. Then:
 *  - "+..." or "00..." is international; a number without plus and without a leading 0 is international digits too
 *    (Telegram sends "971577777777");
 *  - Iranian local "09121234567" and the bare "9121234567" (ten digits starting with 9, as some clients drop the zero)
 *    become +989121234567; "+98 09..." loses the trunk zero;
 *  - the result must be E.164 (8 to 15 digits, no leading zero) and an Iranian number must be +98 and ten digits.
 */
final class Phone
{
    /** @return ?string "+989121234567", or null when the value is not a plausible number */
    public static function normalise(?string $raw): ?string
    {
        if ($raw === null) {
            return null;
        }
        $s = strtr(trim($raw), ['۰' => '0', '۱' => '1', '۲' => '2', '۳' => '3', '۴' => '4', '۵' => '5', '۶' => '6', '۷' => '7', '۸' => '8', '۹' => '9',
            '٠' => '0', '١' => '1', '٢' => '2', '٣' => '3', '٤' => '4', '٥' => '5', '٦' => '6', '٧' => '7', '٨' => '8', '٩' => '9']);
        $s = preg_replace('/[\p{Z}\p{Cf}\p{Cc}\-.()]/u', '', $s) ?? '';
        if ($s === '' || ! preg_match('/^\+?\d+$/', $s)) {
            return null;
        }
        $plus = $s[0] === '+';
        $d = ltrim($s, '+');
        if (! $plus && str_starts_with($d, '00')) {
            $d = substr($d, 2);                              // 00989... international prefix
        } elseif (! $plus && preg_match('/^09\d{9}$/', $d)) {
            $d = '98'.substr($d, 1);                         // 09121234567 local form
        } elseif (! $plus && preg_match('/^9\d{9}$/', $d)) {
            $d = '98'.$d;                                    // 9121234567: the zero was dropped
        }
        if (str_starts_with($d, '980')) {
            $d = '98'.substr($d, 3);                         // +98 09... (the trunk zero kept by mistake)
        }
        if (! preg_match('/^[1-9]\d{7,14}$/', $d)) {
            return null;                                     // E.164: 8 to 15 digits, no leading zero
        }
        if (str_starts_with($d, '98') && ! preg_match('/^98[1-9]\d{9}$/', $d)) {
            return null;                                     // Iran: +98 and ten digits
        }

        return '+'.$d;
    }

    /** "+98912***4567": enough for the owner to recognise it, never the full number in logs or chat. */
    public static function mask(string $e164): string
    {
        return strlen($e164) <= 8 ? '***' : substr($e164, 0, 6).'***'.substr($e164, -4);
    }
}
