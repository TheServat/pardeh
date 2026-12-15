<?php

namespace App\Domain\Releases;

use App\Domain\Site\Settings;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Throwable;

/** Optional: copies release assets to Hub storage for visitors who cannot reach GitHub. Verifies SHA256SUMS first. */
final class MirrorAssets
{
    private const MAX_BYTES = 600 * 1024 * 1024;

    public function run(SafeDownloader $downloader = new SafeDownloader): int
    {
        $global = (bool) Settings::get('releases.mirror');
        $q = DB::table('release_assets')->whereNull('mirror_path')->whereNotNull('sha256');
        if (! $global) {
            $q->where('mirror', true);
        }
        $done = 0;
        foreach ($q->limit(5)->get() as $a) {
            try {
                $path = 'mirror/'.$a->release_id.'/'.basename($a->name);
                $disk = Storage::disk('local');
                $disk->makeDirectory('mirror/'.$a->release_id);
                $tmp = $disk->path('mirror/tmp-'.$a->id);
                // Cap: the declared size when known (never above the hard limit), so the stream is cut off early.
                $cap = $a->size > 0 ? min((int) $a->size, self::MAX_BYTES) : self::MAX_BYTES;
                $h = fopen($tmp, 'wb');
                $fetched = $h !== false && $downloader->fetch((string) $a->url, $h, $cap);
                if ($h !== false) {
                    fclose($h);
                }
                if (! $fetched || ($a->size > 0 && filesize($tmp) !== (int) $a->size) || ! hash_equals($a->sha256, (string) hash_file('sha256', $tmp))) {
                    @unlink($tmp);

                    continue;   // never publish a file that is not from the release host or does not match SHA256SUMS
                }
                rename($tmp, $disk->path($path));
                DB::table('release_assets')->where('id', $a->id)->update(['mirror_path' => $path, 'mirror' => true]);
                $done++;
            } catch (Throwable) {
                continue;
            }
        }

        return $done;
    }
}
