<?php

namespace App\Domain\Content;

/**
 * Parses untrusted WebVTT or SRT into cues [startMs, endMs, text]. Tags are stripped so stored text is plain.
 */
final class SubtitleParser
{
    private const TIME = '(?:(\d{1,3}):)?(\d{1,2}):(\d{2})[.,](\d{1,3})';

    /** @return list<array{0: int, 1: int, 2: string}> */
    public static function parse(string $raw, ?int $maxBytes = null): array
    {
        $limits = config('hub.limits');
        if (strlen($raw) > ($maxBytes ?? $limits['upload_bytes'])) {
            throw new InvalidContent('Subtitle file is too large.');
        }
        if (! mb_check_encoding($raw, 'UTF-8')) {
            throw new InvalidContent('Subtitle file must be UTF-8.');
        }
        $raw = str_replace(["\r\n", "\r"], "\n", ltrim($raw, "\u{FEFF}"));
        $blocks = preg_split('/\n{2,}/', trim($raw)) ?: [];
        $cues = [];
        $lastStart = -1;
        foreach ($blocks as $block) {
            $lines = explode("\n", trim($block));
            $timeIdx = null;
            foreach ($lines as $i => $line) {
                if (str_contains($line, '-->')) {
                    $timeIdx = $i;
                    break;
                }
            }
            if ($timeIdx === null) {
                continue; // WEBVTT header, NOTE, STYLE, or a bare SRT index
            }
            if (! preg_match('/^'.self::TIME.'\s*-->\s*'.self::TIME.'/', trim($lines[$timeIdx]), $m)) {
                throw new InvalidContent('Malformed timestamp: '.mb_substr($lines[$timeIdx], 0, 60));
            }
            $start = self::ms($m[1], $m[2], $m[3], $m[4]);
            $end = self::ms($m[5], $m[6], $m[7], $m[8]);
            if ($end < $start) {
                throw new InvalidContent('A cue ends before it starts.');
            }
            if ($start < $lastStart) {
                throw new InvalidContent('Cue start times must not go backwards.');
            }
            $text = self::plain(implode("\n", array_slice($lines, $timeIdx + 1)));
            if ($text === '') {
                continue;
            }
            if (mb_strlen($text) > $limits['max_cue_chars']) {
                throw new InvalidContent('A cue is too long.');
            }
            $cues[] = [$start, $end, $text];
            $lastStart = $start;
            if (count($cues) > $limits['max_cues']) {
                throw new InvalidContent('Too many cues.');
            }
        }
        if ($cues === []) {
            throw new InvalidContent('No cues found.');
        }

        return $cues;
    }

    /** Strips markup, ASS override tags and control characters; keeps line breaks. */
    public static function plain(string $text): string
    {
        $text = preg_replace('/\{\\\\[^}]*\}/', '', $text) ?? $text;
        $text = preg_replace('/<[^>]*>/', '', $text) ?? $text;
        for ($i = 0; $i < 4; $i++) {  // decode and strip until stable, so plain() is idempotent (stored text re-parses to itself)
            $next = preg_replace('/<[^>]*>/', '', html_entity_decode($text, ENT_QUOTES | ENT_HTML5, 'UTF-8')) ?? $text;
            if ($next === $text) {
                break;
            }
            $text = $next;
        }
        $text = preg_replace('/[^\P{C}\n]+/u', '', $text) ?? $text;
        $lines = array_map('trim', explode("\n", $text));

        return trim(implode("\n", array_filter($lines, fn (string $l) => $l !== '')));
    }

    private static function ms(string $h, string $m, string $s, string $f): int
    {
        return ((int) $h * 3600 + (int) $m * 60 + (int) $s) * 1000 + (int) str_pad($f, 3, '0');
    }
}
