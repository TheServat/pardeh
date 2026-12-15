<?php

namespace App\Domain\Releases;

use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Throwable;

/**
 * Mirrors the latest GitHub release into the database. Run by the scheduler, never per page view; on any failure the
 * last known copy stays untouched.
 */
final class ReleaseSync
{
    public function sync(): bool
    {
        $repo = (string) config('hub.github_repo');
        $timeout = (int) config('hub.releases.timeout');
        try {
            $req = Http::timeout($timeout)->retry(2, 500, throw: false)->acceptJson()->withHeaders(['User-Agent' => 'oly-hub']);
            if (config('hub.releases.token')) {
                $req = $req->withToken((string) config('hub.releases.token'));
            }
            $res = $req->get(sprintf(config('hub.releases.api'), $repo));
            if (! $res->ok()) {
                return false;
            }
            $r = $res->json();
            if (! is_array($r) || empty($r['tag_name']) || ! is_array($r['assets'] ?? null)) {
                return false;
            }
            $sums = [];
            foreach ($r['assets'] as $a) {
                if (strcasecmp((string) ($a['name'] ?? ''), 'SHA256SUMS') === 0 && ! empty($a['browser_download_url'])) {
                    $text = app(SafeDownloader::class)->text((string) $a['browser_download_url'], 256 * 1024, $timeout);
                    $sums = $text === null ? [] : self::parseSums($text);
                }
            }
            $this->store($r, $sums);

            return true;
        } catch (Throwable) {
            return false;
        }
    }

    /** @return array<string, string> file name => sha256 */
    public static function parseSums(string $text): array
    {
        $out = [];
        foreach (preg_split('/\R/', $text) ?: [] as $line) {
            if (preg_match('/^([0-9a-f]{64})\s+\*?(.+)$/i', trim($line), $m)) {
                $out[trim($m[2])] = strtolower($m[1]);
            }
        }

        return $out;
    }

    /**
     * @param  array<string, mixed>  $r  GitHub release payload
     * @param  array<string, string>  $sums
     */
    public function store(array $r, array $sums): void
    {
        DB::transaction(function () use ($r, $sums): void {
            $tag = (string) $r['tag_name'];
            DB::table('releases')->upsert([[
                'tag' => $tag, 'version' => ltrim($tag, 'vV'), 'name' => $r['name'] ?? null, 'body' => mb_substr((string) ($r['body'] ?? ''), 0, 20000),
                'prerelease' => (bool) ($r['prerelease'] ?? false), 'published_at' => isset($r['published_at']) ? date('Y-m-d H:i:s', (int) strtotime($r['published_at'])) : null,
                'synced_at' => now(), 'source' => 'github', 'pinned' => false, 'hidden' => false,
            ]], ['tag'], ['version', 'name', 'body', 'prerelease', 'published_at', 'synced_at']);
            $id = (int) DB::table('releases')->where('tag', $tag)->value('id');
            foreach ($r['assets'] as $a) {
                $m = AssetMatcher::match((string) ($a['name'] ?? ''));
                // Only files of the configured repository's releases are ever stored, mirrored or linked.
                if ($m === null || empty($a['browser_download_url']) || ! ReleaseUrl::isReleaseAsset((string) $a['browser_download_url'])) {
                    continue;
                }
                $row = ['release_id' => $id, 'name' => $a['name'], 'size' => (int) ($a['size'] ?? 0), 'sha256' => $sums[$a['name']] ?? null, 'url' => $a['browser_download_url']] + $m;
                DB::table('release_assets')->upsert([$row + ['visible' => true, 'mirror' => false]], ['release_id', 'name'], ['size', 'sha256', 'url', 'platform', 'arch', 'kind']);
            }
        });
    }
}
