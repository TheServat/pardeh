<?php

namespace App\Domain\Site;

/** Canonical URLs, hreflang pairs and JSON-LD for the public pages (fa at the root, en under /en). */
final class Seo
{
    public static function base(): string
    {
        return rtrim((string) config('app.url'), '/');
    }

    /** Page title in the one house pattern: "{page} · {more…} · {brand}": the Latin site name on English pages, the Persian name on Persian ones (decided by the URL: the controllers set the locale only after they build the title). */
    public static function title(string ...$parts): string
    {
        $parts = array_values(array_filter(array_map(fn ($p) => trim(strip_tags($p)), $parts), fn ($p) => $p !== ''));
        $parts[] = (string) Settings::get(request()->is('en', 'en/*') ? 'site.name' : 'site.name_fa');

        return implode(' · ', $parts);
    }

    /** Meta description: plain text, whitespace collapsed, cut at a word boundary near $max characters. */
    public static function description(string $text, int $max = 160): string
    {
        $text = trim((string) preg_replace('/\s+/u', ' ', html_entity_decode(strip_tags($text), ENT_QUOTES | ENT_HTML5)));
        if (mb_strlen($text) <= $max) {
            return $text;
        }
        $cut = mb_substr($text, 0, $max - 1);
        $space = mb_strrpos($cut, ' ');

        return rtrim($space !== false && $space > $max * 0.6 ? mb_substr($cut, 0, $space) : $cut, " ,.;:-").'…';
    }

    /** Absolute URL of a language-neutral path ("/", "/download") in a language. */
    public static function url(string $lang, string $path): string
    {
        if ($lang === 'en') {
            return self::base().'/en'.($path === '/' ? '/' : $path);
        }

        return self::base().$path;
    }

    /** @return array<string, string> hreflang => url */
    public static function alternates(string $path): array
    {
        return ['fa' => self::url('fa', $path), 'en' => self::url('en', $path), 'x-default' => self::url('fa', $path)];
    }

    /**
     * @param  array<string, mixed>  $s  landing content for the language
     * @param  array{version: string}|null  $release
     * @return list<array<string, mixed>>
     */
    public static function landingJsonLd(string $lang, array $s, ?array $release): array
    {
        $repo = (string) Settings::get('site.repo_url');
        $app = [
            '@context' => 'https://schema.org', '@type' => 'SoftwareApplication', 'name' => Settings::get('site.name'), 'url' => self::url($lang, '/'),
            'applicationCategory' => 'MultimediaApplication', 'operatingSystem' => 'Windows, macOS, Linux, Android', 'description' => $s['description'],
            'image' => self::base().'/brand/cover.png', 'inLanguage' => ['fa', 'en'], 'offers' => ['@type' => 'Offer', 'price' => '0', 'priceCurrency' => 'USD'],
            'author' => ['@type' => 'Person', 'name' => 'Sajjad Servatjoo'], 'downloadUrl' => self::url($lang, '/download'), 'codeRepository' => $repo,
        ];
        if ($release !== null) {
            $app['softwareVersion'] = $release['version'];
        }

        return [
            $app,
            ['@context' => 'https://schema.org', '@type' => 'Organization', 'name' => Settings::get('site.org_name'), 'url' => self::base(), 'logo' => self::base().'/brand/icon-512.png', 'sameAs' => array_values(array_filter([$repo, ...array_column((array) Settings::get('site.social'), 'url')]))],
            ['@context' => 'https://schema.org', '@type' => 'WebSite', 'name' => Settings::get('site.name'), 'url' => self::url($lang, '/'), 'inLanguage' => $lang,
                'potentialAction' => ['@type' => 'SearchAction', 'target' => self::url($lang, '/search').'?q={search_term_string}', 'query-input' => 'required name=search_term_string']],
            ['@context' => 'https://schema.org', '@type' => 'FAQPage', 'mainEntity' => array_map(fn ($qa) => ['@type' => 'Question', 'name' => $qa[0], 'acceptedAnswer' => ['@type' => 'Answer', 'text' => $qa[1]]], $s['faq'])],
        ];
    }

    /**
     * @param  list<array{string, string}>  $trail  [label, url] pairs from the home page down
     * @return array<string, mixed>
     */
    public static function breadcrumbs(array $trail): array
    {
        $items = [];
        foreach ($trail as $i => [$name, $url]) {
            $items[] = ['@type' => 'ListItem', 'position' => $i + 1, 'name' => $name, 'item' => $url];
        }

        return ['@context' => 'https://schema.org', '@type' => 'BreadcrumbList', 'itemListElement' => $items];
    }

    public static function json(mixed $data): string
    {
        return str_replace('</', '<\\/', (string) json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES));
    }
}
