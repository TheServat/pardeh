<?php

namespace App\Domain\Identity;

/** Compact storage and similarity of raw Chromaprint fingerprints (arrays of 32-bit hashes). */
final class Chromaprint
{
    private static ?string $popcount = null;

    /**
     * Packs the head of a fingerprint: little-endian uint32 values, gzip-compressed.
     *
     * @param  list<int>  $hashes
     */
    public static function pack(array $hashes, ?int $maxHashes = null): string
    {
        $maxHashes ??= (int) ceil(config('hub.identity.stored_seconds') / config('hub.identity.hash_seconds'));
        $bin = '';
        foreach (array_chunk(array_slice($hashes, 0, $maxHashes), 4096) as $chunk) {
            $bin .= pack('V*', ...array_map(fn (int $h) => $h & 0xFFFFFFFF, $chunk));
        }

        return (string) gzencode($bin, 9);
    }

    /** @return list<int> */
    public static function unpack(string $packed): array
    {
        $bin = @gzdecode($packed);
        if ($bin === false || $bin === '' || strlen($bin) % 4 !== 0) {
            return [];
        }

        return array_values(unpack('V*', $bin) ?: []);
    }

    /**
     * Best alignment of query `$a` inside stored `$b`.
     * `offset` is in hashes: a[i] corresponds to b[i + offset] (stored time = client time + offset * hash_seconds).
     *
     * @param  list<int>  $a
     * @param  list<int>  $b
     * @return array{similarity: float, offset: int, overlap: int}
     */
    public static function bestMatch(array $a, array $b, ?int $maxOffset = null, ?int $minOverlap = null, ?int $compare = null): array
    {
        $cfg = config('hub.identity');
        $maxOffset ??= $cfg['max_offset_hashes'];
        $minOverlap ??= $cfg['min_overlap'];
        $a = array_slice($a, 0, $compare ?? $cfg['compare_hashes']);
        $na = count($a);
        $nb = count($b);
        $best = ['similarity' => 0.0, 'offset' => 0, 'overlap' => 0];
        $table = self::popcountTable();
        for ($o = -$maxOffset; $o <= $maxOffset; $o++) {
            $from = max(0, -$o);
            $to = min($na, $nb - $o);
            $overlap = $to - $from;
            if ($overlap < $minOverlap) {
                continue;
            }
            $bits = 0;
            for ($i = $from; $i < $to; $i++) {
                $x = $a[$i] ^ $b[$i + $o];
                $bits += ord($table[$x & 0xFFFF]) + ord($table[$x >> 16]);
            }
            $sim = 1.0 - $bits / (32 * $overlap);
            if ($sim > $best['similarity']) {
                $best = ['similarity' => $sim, 'offset' => $o, 'overlap' => $overlap];
            }
        }

        return $best;
    }

    /** The 32-bit hash as a signed integer (PostgreSQL and MySQL INT are signed). */
    public static function signed(int $hash): int
    {
        return $hash > 0x7FFFFFFF ? $hash - 0x100000000 : $hash;
    }

    /** Seconds to add to the stored video's cue times so they fit the client's file. */
    public static function shiftSeconds(int $offsetHashes): float
    {
        return round(-$offsetHashes * (float) config('hub.identity.hash_seconds'), 2);
    }

    private static function popcountTable(): string
    {
        if (self::$popcount === null) {
            $t = '';
            for ($i = 0; $i < 65536; $i++) {
                $n = $i;
                $c = 0;
                while ($n) {
                    $n &= $n - 1;
                    $c++;
                }
                $t .= chr($c);
            }
            self::$popcount = $t;
        }

        return self::$popcount;
    }
}
