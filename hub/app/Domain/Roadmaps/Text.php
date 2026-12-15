<?php

namespace App\Domain\Roadmaps;

use App\Domain\Search\SearchNormalizer;

/**
 * Normaliser for roadmap search, applied identically to indexed text and queries. On top of SearchNormalizer
 * (Arabic yeh/kaf/heh to Persian, ZWNJ and tatweel removed, diacritics stripped, digits to ASCII, lowercase) it
 * keeps technical names intact (c++, c#, .net, node.js) and folds a few more Persian spellings.
 */
final class Text
{
    private const TECH = ['c++' => 'cpp', 'c#' => 'csharp', 'f#' => 'fsharp', 'asp.net' => 'aspnet', '.net' => 'dotnet', 'node.js' => 'nodejs', 'vue.js' => 'vuejs', 'next.js' => 'nextjs', 'react.js' => 'reactjs', 'd3.js' => 'd3js'];

    /** Joined form: "می‌خواهم" and "میخواهم" are the same. */
    public static function normalize(string $text): string
    {
        return self::fold($text);
    }

    /** ZWNJ read as a space ("نرم‌افزار" -> "نرم افزار"). */
    public static function spaced(string $text): string
    {
        return self::fold(str_replace("\u{200C}", ' ', $text));
    }

    /** Text for the index: the joined form plus the spaced form when they differ, so both spellings of a word match. */
    public static function index(string $text): string
    {
        $a = self::normalize($text);
        $b = self::spaced($text);

        return $a === $b ? $a : $a.' '.$b;
    }

    public static function query(string $text): string
    {
        return trim((string) preg_replace('/\s+/u', ' ', self::fold($text)));
    }

    /** @return list<string> */
    public static function words(string $text): array
    {
        $q = self::query($text);

        return $q === '' ? [] : explode(' ', $q);
    }

    /** Dice coefficient over character trigrams (0..1); the PHP twin of pg_trgm similarity, used off PostgreSQL and for "did you mean". */
    public static function similarity(string $a, string $b): float
    {
        $x = self::trigrams($a);
        $y = self::trigrams($b);
        if ($x === [] || $y === []) {
            return 0.0;
        }

        return 2 * count(array_intersect_key($x, $y)) / (count($x) + count($y));
    }

    private static function fold(string $text): string
    {
        $text = mb_strtolower($text);
        foreach (self::TECH as $from => $to) {
            $text = (string) preg_replace('/(?<![\p{L}\p{N}])'.preg_quote($from, '/').'(?![\p{L}\p{N}])/u', $to, $text);
        }
        $text = strtr($text, ["\u{0624}" => "\u{0648}", "\u{0626}" => "\u{06CC}", "\u{06D3}" => "\u{06CC}", "\u{06D2}" => "\u{06CC}", "\u{06BE}" => "\u{0647}"]);
        $text = SearchNormalizer::query($text);

        return (string) preg_replace('/\x{0627}{2,}/u', "\u{0627}", $text);   // "جاوااسکریپت" == "جاواسکریپت"
    }

    /** @return array<string, true> */
    private static function trigrams(string $s): array
    {
        $out = [];
        foreach (explode(' ', self::query($s)) as $w) {
            if ($w === '') {
                continue;
            }
            $w = '  '.$w.' ';
            $n = mb_strlen($w);
            for ($i = 0; $i + 3 <= $n; $i++) {
                $out[mb_substr($w, $i, 3)] = true;
            }
        }

        return $out;
    }
}
