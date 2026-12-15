<?php

namespace App\Domain\Site;

use App\Models\User;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use InvalidArgumentException;

/**
 * Landing content, one entry per language (`landing.fa`, `landing.en`) with a draft and a published copy.
 * Built-in defaults (resources/data/landing.json) are used until the first publish, so the site works on the
 * first deploy without seeding. Publishing bumps the content version, which is what invalidates cached pages.
 */
final class Cms
{
    public const LANGS = ['fa', 'en'];

    /** @return array<string, mixed> */
    public static function defaults(string $lang): array
    {
        /** @var array<string, array<string, mixed>> $all */
        $all = json_decode((string) file_get_contents(resource_path('data/landing.json')), true, 512, JSON_THROW_ON_ERROR);

        return $all[$lang] ?? throw new InvalidArgumentException('Unknown language');
    }

    /** Short hash of the defaults file, computed once per process. */
    private static function defaultsFingerprint(): string
    {
        static $hash = null;

        return $hash ??= substr((string) md5_file(resource_path('data/landing.json')), 0, 12);
    }

    /** @return array<string, mixed> Published content (what visitors see), cached per content version. */
    public static function published(string $lang): array
    {
        // The key also carries a fingerprint of the built-in defaults, so a release that adds template fields never
        // serves content cached by the previous release (that once broke the page until the cache was cleared).
        return Cache::remember("cms:$lang:".Settings::version().':'.self::defaultsFingerprint(), 3600, function () use ($lang): array {
            $row = DB::table('cms_entries')->where('key', "landing.$lang")->first();

            // Defaults fill any field a copy published before a newer template does not have yet (new sections never break the page).
            return $row !== null && $row->published !== null ? array_replace(self::defaults($lang), json_decode((string) $row->published, true)) : self::defaults($lang);
        });
    }

    /** @return array<string, mixed> The draft if there is one, otherwise the published copy (for the editor and previews). */
    public static function draft(string $lang): array
    {
        $row = DB::table('cms_entries')->where('key', "landing.$lang")->first();
        if ($row !== null && $row->draft !== null) {
            return array_replace(self::defaults($lang), json_decode((string) $row->draft, true));
        }

        return self::published($lang);
    }

    public static function hasDraft(string $lang): bool
    {
        return DB::table('cms_entries')->where('key', "landing.$lang")->whereNotNull('draft')->exists();
    }

    /**
     * Throws when the content does not have the shape the template needs: same keys, same types, same row widths.
     *
     * @param  array<string, mixed>  $content
     */
    public static function validate(string $lang, array $content): void
    {
        foreach (self::defaults($lang) as $key => $ref) {
            if (! array_key_exists($key, $content) || gettype($content[$key]) !== gettype($ref)) {
                throw new InvalidArgumentException("Field $key is missing or has the wrong type");
            }
            if (is_array($ref)) {
                $width = is_array($ref[0] ?? null) ? count($ref[0]) : null;
                foreach ($content[$key] as $row) {
                    $ok = $width === null ? is_string($row) : (is_array($row) && count($row) === $width && count(array_filter($row, 'is_string')) === $width);
                    if (! $ok) {
                        throw new InvalidArgumentException("Field $key has a malformed entry");
                    }
                }
                if (count($content[$key]) !== count($ref) && $key === 'shots') {
                    throw new InvalidArgumentException('Exactly one label per screenshot is needed');
                }
            }
        }
        $flat = json_encode($content, JSON_UNESCAPED_UNICODE) ?: '';
        if (strlen($flat) > 60_000) {
            throw new InvalidArgumentException('Content is too large');
        }
    }

    /** @param array<string, mixed> $content */
    public static function saveDraft(string $lang, array $content, ?User $by): void
    {
        self::validate($lang, $content);
        DB::table('cms_entries')->upsert([[
            'key' => "landing.$lang", 'draft' => json_encode($content, JSON_UNESCAPED_UNICODE), 'updated_by' => $by?->id, 'updated_at' => now(),
        ]], ['key'], ['draft', 'updated_by', 'updated_at']);
        Audit::log($by, 'cms.draft', 'cms', "landing.$lang");
    }

    public static function publish(string $lang, ?User $by): void
    {
        DB::transaction(function () use ($lang, $by): void {
            $row = DB::table('cms_entries')->where('key', "landing.$lang")->lockForUpdate()->first();
            if ($row === null || $row->draft === null) {
                throw new InvalidArgumentException('Nothing to publish');
            }
            self::validate($lang, json_decode((string) $row->draft, true));
            DB::table('cms_entries')->where('key', "landing.$lang")->update(['published' => $row->draft, 'draft' => null, 'published_at' => now(), 'updated_by' => $by?->id]);
            Audit::log($by, 'cms.publish', 'cms', "landing.$lang", $row->published === null ? null : json_decode((string) $row->published, true), json_decode((string) $row->draft, true));
        });
        Settings::bump();
    }

    public static function discardDraft(string $lang, ?User $by): void
    {
        DB::table('cms_entries')->where('key', "landing.$lang")->update(['draft' => null]);
        Audit::log($by, 'cms.discard', 'cms', "landing.$lang");
    }
}
