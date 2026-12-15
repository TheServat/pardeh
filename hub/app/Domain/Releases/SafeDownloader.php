<?php

namespace App\Domain\Releases;

use Illuminate\Support\Facades\Http;

/**
 * Fetches a release file with a hard byte cap. Redirects are followed by hand so every hop is checked against the
 * {@see ReleaseUrl} allowlist, and the body is streamed to the handle and cut off as soon as the cap is exceeded, so
 * a hostile or broken server can neither reach an internal address nor fill the disk.
 */
final class SafeDownloader
{
    private const MAX_HOPS = 5;

    /**
     * @param  resource  $handle  writable stream; the caller discards it on false
     */
    public function fetch(string $url, $handle, int $maxBytes, int $timeout = 600): bool
    {
        if (! ReleaseUrl::isReleaseAsset($url)) {
            return false;
        }
        for ($hop = 0; $hop <= self::MAX_HOPS; $hop++) {
            $res = Http::timeout($timeout)->connectTimeout(10)->withOptions(['allow_redirects' => false, 'stream' => true])
                ->withHeaders(['User-Agent' => 'oly-hub'])->get($url);
            if ($res->redirect()) {
                $next = (string) $res->header('Location');
                $url = $this->resolve($url, $next);
                if ($url === '' || ! ReleaseUrl::isAllowedHop($url)) {
                    return false;
                }

                continue;
            }
            if (! $res->ok()) {
                return false;
            }
            $declared = (int) $res->header('Content-Length');
            if ($declared > $maxBytes) {
                return false;
            }
            $body = $res->toPsrResponse()->getBody();
            $written = 0;
            while (! $body->eof()) {
                $chunk = $body->read(65536);
                $written += strlen($chunk);
                if ($written > $maxBytes) {
                    return false;
                }
                if ($chunk !== '' && fwrite($handle, $chunk) === false) {
                    return false;
                }
            }

            return true;
        }

        return false;   // too many redirects
    }

    /** Small text file (for example SHA256SUMS), capped; null on any refusal. */
    public function text(string $url, int $maxBytes, int $timeout): ?string
    {
        $h = fopen('php://temp', 'w+b');
        if ($h === false || ! $this->fetch($url, $h, $maxBytes, $timeout)) {
            return null;
        }
        rewind($h);

        return (string) stream_get_contents($h);
    }

    private function resolve(string $base, string $location): string
    {
        if ($location === '') {
            return '';
        }
        if (preg_match('#^[a-z][a-z0-9+.-]*:#i', $location) === 1) {
            return $location;
        }
        $b = parse_url($base);
        if (! is_array($b) || ! isset($b['host'])) {
            return '';
        }
        $origin = 'https://'.$b['host'];

        return str_starts_with($location, '/') ? $origin.$location : '';   // relative paths are not needed for GitHub
    }
}
