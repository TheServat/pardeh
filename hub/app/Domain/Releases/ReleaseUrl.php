<?php

namespace App\Domain\Releases;

/**
 * Allowlist for release file URLs. GitHub's API is trusted for the file list, but a URL is only followed or shown when
 * it is https on github.com under `/<configured repo>/releases/download/`; downloads may redirect to GitHub's own
 * release storage hosts. Anything else (other hosts, http, credentials, odd ports, internal addresses) is refused.
 */
final class ReleaseUrl
{
    /** Hosts GitHub redirects release downloads to. */
    private const STORAGE_HOSTS = ['objects.githubusercontent.com', 'release-assets.githubusercontent.com'];

    /** The initial, public URL of a release asset of the configured repository. */
    public static function isReleaseAsset(string $url): bool
    {
        $p = self::parse($url);
        $repo = trim((string) config('hub.github_repo'), '/');
        if ($p === null || $repo === '' || strtolower($p['host']) !== 'github.com') {
            return false;
        }

        return str_starts_with(strtolower($p['path']), strtolower('/'.$repo.'/releases/download/')) && ! str_contains($p['path'], '..');
    }

    /** A redirect hop: the release asset URL itself or one of GitHub's release storage hosts. */
    public static function isAllowedHop(string $url): bool
    {
        $p = self::parse($url);

        return $p !== null && (in_array(strtolower($p['host']), self::STORAGE_HOSTS, true) || self::isReleaseAsset($url));
    }

    /** The URL when it passes the allowlist, otherwise the fallback (used when rendering links). */
    public static function safeOr(?string $url, string $fallback): string
    {
        return $url !== null && self::isReleaseAsset($url) ? $url : $fallback;
    }

    /** @return array{host: string, path: string}|null */
    private static function parse(string $url): ?array
    {
        $p = parse_url($url);
        if (! is_array($p) || strtolower((string) ($p['scheme'] ?? '')) !== 'https' || ! isset($p['host']) || isset($p['user']) || isset($p['pass'])
            || (isset($p['port']) && $p['port'] !== 443) || preg_match('/[\x00-\x20\x7f]/', $url) === 1) {
            return null;
        }

        return ['host' => $p['host'], 'path' => (string) ($p['path'] ?? '/')];
    }
}
