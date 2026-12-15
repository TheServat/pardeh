<?php

namespace App\Domain\Profile;

/**
 * 32 built-in avatars drawn here as simple flat SVG compositions (4 head shapes x 8 faces, our own work, no third-party
 * artwork or licence), and the colour choices for their background. Also the generated initials avatar.
 */
final class AvatarPresets
{
    public const COLORS = ['#7c5cff', '#ff6b8a', '#ff9f43', '#f5c542', '#2ec4a6', '#32a8e8', '#4f6df5', '#e0503f', '#8b8fa8', '#2d2a45'];

    private const INK = '#1c1830';

    /** @return list<string> ids a01 ... a32 */
    public static function ids(): array
    {
        return array_map(fn (int $i) => sprintf('a%02d', $i), range(1, 32));
    }

    public static function valid(string $id): bool
    {
        return preg_match('/^a(0[1-9]|[12]\d|3[0-2])$/', $id) === 1;
    }

    public static function validColor(string $c): bool
    {
        return in_array(strtolower($c), self::COLORS, true);
    }

    public static function svg(string $id, string $bg): string
    {
        $n = (int) substr($id, 1) - 1;
        $bg = self::validColor($bg) ? strtolower($bg) : self::COLORS[0];

        return self::wrap($bg, self::head($n % 4).self::face(intdiv($n, 4)));
    }

    /** Initials on a colour picked from the user id, used until a person chooses something. */
    public static function initials(int $userId, string $label): string
    {
        $words = preg_split('/[\s._-]+/u', trim($label), -1, PREG_SPLIT_NO_EMPTY) ?: [];
        $text = mb_strtoupper(mb_substr($words[0] ?? '?', 0, 1).(isset($words[1]) ? mb_substr($words[1], 0, 1) : ''));
        $bg = self::COLORS[$userId % count(self::COLORS)];

        return self::wrap($bg, '<text x="50" y="50" text-anchor="middle" dominant-baseline="central" font-family="Vazirmatn, Arial, sans-serif" font-size="'.(mb_strlen($text) > 1 ? 36 : 44).'" font-weight="700" fill="#fff">'.htmlspecialchars($text, ENT_XML1 | ENT_QUOTES, 'UTF-8').'</text>');
    }

    private static function wrap(string $bg, string $inner): string
    {
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="256" height="256"><rect width="100" height="100" fill="'.$bg.'"/>'.$inner.'</svg>';
    }

    private static function head(int $shape): string
    {
        return match ($shape) {
            0 => '<circle cx="50" cy="52" r="30" fill="#fff"/>',
            1 => '<rect x="20" y="22" width="60" height="60" rx="18" fill="#fff"/>',
            2 => '<path d="M50 20 L78 40 L68 78 H32 L22 40 Z" fill="#fff"/>',
            default => '<path d="M50 18 C72 38 80 52 80 60 A30 30 0 0 1 20 60 C20 52 28 38 50 18 Z" fill="#fff"/>',
        };
    }

    private static function face(int $f): string
    {
        $i = self::INK;

        return match ($f) {
            0 => "<circle cx=\"40\" cy=\"52\" r=\"4\" fill=\"$i\"/><circle cx=\"60\" cy=\"52\" r=\"4\" fill=\"$i\"/><path d=\"M40 64 Q50 73 60 64\" stroke=\"$i\" stroke-width=\"3.5\" fill=\"none\" stroke-linecap=\"round\"/>",
            1 => "<path d=\"M35 52 H45 M55 52 H65\" stroke=\"$i\" stroke-width=\"3.5\" stroke-linecap=\"round\"/><circle cx=\"50\" cy=\"66\" r=\"4\" fill=\"$i\"/>",
            2 => "<circle cx=\"40\" cy=\"52\" r=\"4\" fill=\"$i\"/><path d=\"M55 52 H65\" stroke=\"$i\" stroke-width=\"3.5\" stroke-linecap=\"round\"/><path d=\"M40 64 Q50 73 60 64\" stroke=\"$i\" stroke-width=\"3.5\" fill=\"none\" stroke-linecap=\"round\"/>",
            3 => "<rect x=\"32\" y=\"46\" width=\"15\" height=\"11\" rx=\"3\" fill=\"$i\"/><rect x=\"53\" y=\"46\" width=\"15\" height=\"11\" rx=\"3\" fill=\"$i\"/><path d=\"M47 51 H53\" stroke=\"$i\" stroke-width=\"3\"/><path d=\"M42 66 H58\" stroke=\"$i\" stroke-width=\"3.5\" stroke-linecap=\"round\"/>",
            4 => "<circle cx=\"40\" cy=\"52\" r=\"6\" fill=\"$i\"/><circle cx=\"60\" cy=\"52\" r=\"6\" fill=\"$i\"/><circle cx=\"50\" cy=\"68\" r=\"5\" fill=\"none\" stroke=\"$i\" stroke-width=\"3.5\"/>",
            5 => "<path d=\"M26 34 L34 22 L42 32 M74 34 L66 22 L58 32\" stroke=\"$i\" stroke-width=\"3.5\" fill=\"none\" stroke-linejoin=\"round\" stroke-linecap=\"round\"/><circle cx=\"41\" cy=\"52\" r=\"3.5\" fill=\"$i\"/><circle cx=\"59\" cy=\"52\" r=\"3.5\" fill=\"$i\"/><path d=\"M46 62 L50 66 L54 62 M30 62 H38 M62 62 H70\" stroke=\"$i\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\"/>",
            6 => "<path d=\"M50 20 V12\" stroke=\"$i\" stroke-width=\"3.5\" stroke-linecap=\"round\"/><circle cx=\"50\" cy=\"10\" r=\"3.5\" fill=\"$i\"/><rect x=\"34\" y=\"46\" width=\"11\" height=\"11\" rx=\"2\" fill=\"$i\"/><rect x=\"55\" y=\"46\" width=\"11\" height=\"11\" rx=\"2\" fill=\"$i\"/><path d=\"M40 68 H60\" stroke=\"$i\" stroke-width=\"3.5\" stroke-linecap=\"round\"/>",
            default => "<path d=\"M35 47 L45 57 M45 47 L35 57 M55 47 L65 57 M65 47 L55 57\" stroke=\"$i\" stroke-width=\"3.5\" stroke-linecap=\"round\"/><path d=\"M40 66 Q50 60 60 66\" stroke=\"$i\" stroke-width=\"3.5\" fill=\"none\" stroke-linecap=\"round\"/>",
        };
    }
}
