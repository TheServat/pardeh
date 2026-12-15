<?php

namespace App\Domain\Roadmaps;

use Illuminate\Support\Str;

/**
 * Safe Markdown for notes, practice text and descriptions: raw HTML is stripped, images are dropped, only https links
 * survive (with rel="nofollow ugc noopener"), code blocks are kept (CSS renders them LTR inside RTL text).
 */
final class Markdown
{
    public static function render(?string $markdown): string
    {
        $markdown = trim(mb_substr((string) $markdown, 0, 12000));
        if ($markdown === '') {
            return '';
        }
        $html = Str::markdown($markdown, ['html_input' => 'strip', 'allow_unsafe_links' => false, 'max_nesting_level' => 12]);
        $html = (string) preg_replace('/<img\b[^>]*>/i', '', $html);
        $html = (string) preg_replace_callback('/<a href="([^"]*)"([^>]*)>/i', function (array $m): string {
            return self::safeUrl(html_entity_decode($m[1])) !== null ? '<a href="'.e(html_entity_decode($m[1])).'" rel="nofollow ugc noopener" target="_blank">' : '<a>';
        }, $html);

        return $html;
    }

    /** An https URL without credentials, or null. */
    public static function safeUrl(string $url): ?string
    {
        $url = trim($url);
        $p = parse_url($url);
        if (strlen($url) > 500 || $p === false || strtolower((string) ($p['scheme'] ?? '')) !== 'https' || empty($p['host']) || isset($p['user']) || isset($p['pass'])) {
            return null;
        }

        return filter_var($url, FILTER_VALIDATE_URL) === false ? null : $url;
    }
}
