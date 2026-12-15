<?php

namespace App\Domain\Identity;

use App\Models\Video;

/** Turns any supported video URL into a stable `platform` + `key` pair. */
final class UrlNormalizer
{
    private const YOUTUBE_HOSTS = ['youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtube-nocookie.com', 'youtu.be'];

    private const TRACKING = ['fbclid', 'gclid', 'igshid', 'ref', 'si', 'feature', 'pp', 'mc_cid', 'mc_eid'];

    /** @return array{platform: int, key: string}|null null when the input is not an http(s) URL */
    public static function normalize(string $url): ?array
    {
        $url = trim($url);
        if (strlen($url) > 2048 || ! preg_match('#^https?://#i', $url)) {
            return null;
        }
        $parts = parse_url($url);
        if ($parts === false || empty($parts['host'])) {
            return null;
        }
        $host = strtolower(preg_replace('/^(www\.|m\.)/i', '', $parts['host']) ?? $parts['host']);
        $path = $parts['path'] ?? '/';
        parse_str($parts['query'] ?? '', $query);
        $segments = array_values(array_filter(explode('/', $path), fn (string $s) => $s !== ''));

        if (in_array($host, self::YOUTUBE_HOSTS, true)) {
            $id = self::youtubeId($host, $segments, $query);

            return $id === null ? null : ['platform' => Video::PLATFORM_YOUTUBE, 'key' => 'yt:'.$id];
        }
        if ($host === 'aparat.com') {
            $id = self::aparatId($segments);
            if ($id !== null) {
                return ['platform' => Video::PLATFORM_APARAT, 'key' => 'aparat:'.$id];
            }
        }
        if ($host === 'vimeo.com' || $host === 'player.vimeo.com') {
            foreach (array_reverse($segments) as $segment) {
                if (ctype_digit($segment)) {
                    return ['platform' => Video::PLATFORM_VIMEO, 'key' => 'vimeo:'.$segment];
                }
            }
        }
        if ($host === 'dai.ly' && isset($segments[0])) {
            return ['platform' => Video::PLATFORM_DAILYMOTION, 'key' => 'dm:'.$segments[0]];
        }
        if ($host === 'dailymotion.com') {
            $i = array_search('video', $segments, true);
            if ($i !== false && isset($segments[$i + 1])) {
                return ['platform' => Video::PLATFORM_DAILYMOTION, 'key' => 'dm:'.strtok($segments[$i + 1], '_')];
            }
        }

        return ['platform' => Video::PLATFORM_OTHER, 'key' => self::generic($host, $parts, $path, $query)];
    }

    /**
     * @param  list<string>  $segments
     * @param  array<string, mixed>  $query
     */
    private static function youtubeId(string $host, array $segments, array $query): ?string
    {
        $candidate = match (true) {
            $host === 'youtu.be' => $segments[0] ?? '',
            ($segments[0] ?? '') === 'watch' => is_string($query['v'] ?? null) ? $query['v'] : '',
            in_array($segments[0] ?? '', ['shorts', 'embed', 'live', 'v'], true) => $segments[1] ?? '',
            default => '',
        };

        return preg_match('/^[A-Za-z0-9_-]{11}$/', $candidate) ? $candidate : null;
    }

    /** @param  list<string>  $segments */
    private static function aparatId(array $segments): ?string
    {
        if (($segments[0] ?? '') === 'v' && isset($segments[1])) {
            return $segments[1];
        }
        $i = array_search('videohash', $segments, true);

        return $i !== false && isset($segments[$i + 1]) ? $segments[$i + 1] : null;
    }

    /**
     * @param  array<string, mixed>  $parts
     * @param  array<string, mixed>  $query
     */
    private static function generic(string $host, array $parts, string $path, array $query): string
    {
        $port = $parts['port'] ?? null;
        $port = in_array($port, [null, 80, 443], true) ? '' : ':'.$port;
        $path = '/'.trim((string) preg_replace('#/+#', '/', $path), '/');
        foreach (array_keys($query) as $key) {
            if (str_starts_with((string) $key, 'utm_') || in_array($key, self::TRACKING, true)) {
                unset($query[$key]);
            }
        }
        ksort($query);
        $qs = $query === [] ? '' : '?'.http_build_query($query);
        $key = 'url:'.$host.$port.$path.$qs;

        return strlen($key) > 180 ? 'url:h:'.sha1($key) : $key;
    }
}
