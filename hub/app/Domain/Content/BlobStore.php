<?php

namespace App\Domain\Content;

use App\Support\Bin;
use Illuminate\Support\Facades\DB;
use RuntimeException;

/** Content-addressed, reference-counted, compressed payload storage. Binary columns, no base64. */
final class BlobStore
{
    public const RAW = 0;

    public const GZIP = 1;

    public const ZSTD = 2;

    /** Stores the payload once and takes one reference. Returns its sha256 (binary). */
    public function put(string $payload): string
    {
        $sha = hash('sha256', $payload, true);
        [$codec, $data] = $this->compress($payload);
        DB::table('blobs')->insertOrIgnore(['sha256' => Bin::w($sha), 'codec' => $codec, 'original_size' => strlen($payload), 'refs' => 0, 'data' => Bin::w($data)]);
        DB::table('blobs')->where('sha256', Bin::w($sha))->update(['refs' => DB::raw('refs + 1'), 'orphaned_at' => null]);

        return $sha;
    }

    public function release(string $sha): void
    {
        DB::table('blobs')->where('sha256', Bin::w($sha))->where('refs', '>', 0)->update(['refs' => DB::raw('refs - 1')]);
        DB::table('blobs')->where('sha256', Bin::w($sha))->where('refs', 0)->whereNull('orphaned_at')->update(['orphaned_at' => now()]);
    }

    public function get(string $sha): string
    {
        $row = DB::table('blobs')->where('sha256', Bin::w($sha))->first(['codec', 'data']);
        if ($row === null) {
            throw new RuntimeException('Blob missing.');
        }
        $data = Bin::r($row->data);

        return match ((int) $row->codec) {
            self::RAW => $data,
            self::GZIP => (string) gzdecode($data),
            self::ZSTD => (string) (function_exists('zstd_uncompress') ? zstd_uncompress($data) : throw new RuntimeException('zstd extension missing')),
            default => throw new RuntimeException('Unknown codec'),
        };
    }

    /** Deletes blobs nobody references that stayed orphaned for at least `$graceHours`. */
    public function purgeOrphans(int $graceHours = 24): int
    {
        return DB::table('blobs')->where('refs', 0)->whereNotNull('orphaned_at')->where('orphaned_at', '<', now()->subHours($graceHours))->delete();
    }

    /** @return array{0: int, 1: string} */
    private function compress(string $payload): array
    {
        if (function_exists('zstd_compress')) {
            $codec = self::ZSTD;
            $data = (string) zstd_compress($payload, 19);
        } else {
            $codec = self::GZIP;
            $data = (string) gzencode($payload, 9);
        }

        return strlen($data) < strlen($payload) ? [$codec, $data] : [self::RAW, $payload];
    }
}
