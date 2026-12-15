<?php

namespace App\Domain\Search;

/**
 * One normalisation for indexed text and queries: Arabic yeh/kaf and heh variants to Persian, ZWNJ/ZWJ and tatweel
 * removed, diacritics stripped, Arabic-Indic and Persian digits to ASCII, lowercase, punctuation to spaces.
 */
final class SearchNormalizer
{
    private const MAP = [
        "\u{064A}" => "\u{06CC}", "\u{0649}" => "\u{06CC}", "\u{0643}" => "\u{06A9}", "\u{0629}" => "\u{0647}", "\u{06C0}" => "\u{0647}",
        "\u{0623}" => "\u{0627}", "\u{0625}" => "\u{0627}", "\u{0671}" => "\u{0627}",
        "\u{200C}" => '', "\u{200D}" => '', "\u{0640}" => '', "\u{200F}" => '', "\u{200E}" => '',
    ];

    public static function normalize(string $text): string
    {
        $text = strtr($text, self::MAP);
        $text = preg_replace('/[\x{064B}-\x{065F}\x{0670}\x{06D6}-\x{06ED}]/u', '', $text) ?? $text;
        $digits = [];
        foreach (range(0, 9) as $i) {
            $digits[mb_chr(0x06F0 + $i)] = (string) $i;
            $digits[mb_chr(0x0660 + $i)] = (string) $i;
        }
        $text = strtr($text, $digits);
        $text = mb_strtolower($text);
        $text = preg_replace('/[^\p{L}\p{N}\n]+/u', ' ', $text) ?? $text;
        $text = preg_replace('/ *\n+ */', "\n", $text) ?? $text;

        return trim($text);
    }

    /** Single-line form for queries. */
    public static function query(string $text): string
    {
        return trim((string) preg_replace('/\s+/u', ' ', self::normalize($text)));
    }

    /** @return list<string> */
    public static function words(string $text): array
    {
        $q = self::query($text);

        return $q === '' ? [] : explode(' ', $q);
    }
}
