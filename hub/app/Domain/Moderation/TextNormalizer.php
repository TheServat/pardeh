<?php

namespace App\Domain\Moderation;

/**
 * Turns text into comparable token lists for the term matcher. Persian and English evasion tricks are undone first:
 * Arabic yeh/kaf/heh to Persian, diacritics, ZWNJ and other invisible characters, tatweel, Persian/Arabic digits,
 * letters spread with spaces or dots ("s e x", "s.e.x"), stretched letters ("seeex") and common leetspeak ("p0rn").
 */
final class TextNormalizer
{
    private const MAP = [
        "\u{064A}" => "\u{06CC}", "\u{0649}" => "\u{06CC}", "\u{06D0}" => "\u{06CC}", "\u{06CE}" => "\u{06CC}", "\u{0626}" => "\u{06CC}",
        "\u{0643}" => "\u{06A9}", "\u{06AA}" => "\u{06A9}", "\u{0629}" => "\u{0647}", "\u{06C0}" => "\u{0647}", "\u{06C1}" => "\u{0647}", "\u{06BE}" => "\u{0647}",
        "\u{0623}" => "\u{0627}", "\u{0625}" => "\u{0627}", "\u{0622}" => "\u{0627}", "\u{0671}" => "\u{0627}", "\u{0624}" => "\u{0648}",
        "\u{0640}" => '', "\u{200B}" => '', "\u{200C}" => '', "\u{200D}" => '', "\u{200E}" => '', "\u{200F}" => '', "\u{2060}" => '', "\u{FEFF}" => '', "\u{00AD}" => '',
        "\u{202A}" => '', "\u{202B}" => '', "\u{202C}" => '', "\u{202D}" => '', "\u{202E}" => '', "\u{2066}" => '', "\u{2067}" => '', "\u{2068}" => '', "\u{2069}" => '',
    ];

    private const LEET = ['0' => 'o', '1' => 'i', '3' => 'e', '4' => 'a', '5' => 's', '7' => 't', '@' => 'a', '$' => 's', '!' => 'i', '+' => 't'];

    /** Lowercased text with letters unified, invisible characters and diacritics removed and digits made ASCII. */
    public static function fold(string $text): string
    {
        $text = strtr($text, self::MAP);
        $text = preg_replace('/[\x{064B}-\x{065F}\x{0670}\x{06D6}-\x{06ED}\x{0300}-\x{036F}]/u', '', $text) ?? $text;
        $digits = [];
        for ($i = 0; $i < 10; $i++) {
            $digits[mb_chr(0x06F0 + $i)] = (string) $i;
            $digits[mb_chr(0x0660 + $i)] = (string) $i;
        }

        return mb_strtolower(strtr($text, $digits));
    }

    /** @return list<string> */
    public static function tokens(string $folded): array
    {
        $clean = trim((string) preg_replace('/[^\p{L}\p{N}]+/u', ' ', $folded));

        return $clean === '' ? [] : explode(' ', $clean);
    }

    /**
     * Every reading of the text worth matching, as token lists keyed by view name. The plain reading is always first.
     *
     * @return array<string, list<string>>
     */
    public static function views(string $text): array
    {
        $folded = self::fold($text);
        $plain = self::tokens($folded);
        $views = ['plain' => $plain];
        $add = function (string $name, array $tokens) use (&$views, $plain): void {
            if ($tokens !== $plain && $tokens !== []) {
                $views[$name] = $tokens;
            }
        };
        $add('spaced', self::joinSpaced($plain));
        $add('stretch1', self::squeeze($plain, 1));
        $add('stretch2', self::squeeze($plain, 2));
        $add('leet', self::squeeze(self::leet($folded), 1));

        return $views;
    }

    /** "s e x" or "s.e.x": three or more single-letter tokens in a row become one token. @param list<string> $tokens @return list<string> */
    private static function joinSpaced(array $tokens): array
    {
        $out = [];
        $run = [];
        foreach ([...$tokens, null] as $t) {
            if ($t !== null && mb_strlen($t) === 1 && preg_match('/^\p{L}$/u', $t) === 1) {
                $run[] = $t;

                continue;
            }
            $out = [...$out, ...(count($run) >= 3 ? [implode('', $run)] : $run)];
            $run = [];
            if ($t !== null) {
                $out[] = $t;
            }
        }

        return $out;
    }

    /** Runs of three or more equal letters shrink to `$keep` letters. @param list<string> $tokens @return list<string> */
    private static function squeeze(array $tokens, int $keep): array
    {
        return array_map(fn (string $t) => (string) preg_replace('/(\p{L})\1{2,}/u', str_repeat('$1', $keep), $t), $tokens);
    }

    /** Leetspeak inside Latin words: only chunks with two or more letters and a substitute character are rewritten. @return list<string> */
    private static function leet(string $folded): array
    {
        $mapped = preg_replace_callback('/[a-z0-9@$!+]{3,}/', function (array $m): string {
            $chunk = $m[0];
            if (preg_match_all('/[a-z]/', $chunk) < 2 || preg_match('/[013457@$!+]/', $chunk) !== 1) {
                return $chunk;
            }

            return strtr(rtrim($chunk, '!+'), self::LEET).substr($chunk, strlen(rtrim($chunk, '!+')));
        }, $folded) ?? $folded;

        return self::tokens($mapped);
    }
}
