<?php

namespace App\Domain\Content;

/** Canonical WebVTT: times in ms precision, trimmed text, LF only, no cue identifiers. Hashing runs on this form. */
final class CueFormat
{
    /** @param  list<array{0: int, 1: int, 2: string}>  $cues */
    public static function toVtt(array $cues): string
    {
        $out = "WEBVTT\n";
        foreach ($cues as [$start, $end, $text]) {
            $out .= "\n".self::time($start).' --> '.self::time($end)."\n".$text."\n";
        }

        return $out;
    }

    public static function time(int $ms): string
    {
        return sprintf('%02d:%02d:%02d.%03d', intdiv($ms, 3600000), intdiv($ms, 60000) % 60, intdiv($ms, 1000) % 60, $ms % 1000);
    }

    /** Canonical text for non-cue kinds (summary Markdown, chapters, glossary). */
    public static function canonicalText(string $raw): string
    {
        if (strlen($raw) > config('hub.limits.text_bytes') || ! mb_check_encoding($raw, 'UTF-8')) {
            throw new InvalidContent('Text is too large or not UTF-8.');
        }
        $text = str_replace(["\r\n", "\r"], "\n", $raw);
        $text = preg_replace('/<\/?[a-zA-Z!][^>]*>/', '', $text) ?? $text;   // no raw HTML is ever stored
        $text = preg_replace('/[^\P{C}\n\t]+/u', '', $text) ?? $text;
        $text = trim(implode("\n", array_map('rtrim', explode("\n", $text))))."\n";
        if (trim($text) === '') {
            throw new InvalidContent('Content is empty.');
        }
        if (in_array($text[0], ['[', '{'], true)) {
            $decoded = json_decode($text, true);
            if (json_last_error() !== JSON_ERROR_NONE) {
                throw new InvalidContent('Invalid JSON.');
            }
            $text = json_encode($decoded, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR)."\n";
        }

        return $text;
    }
}
