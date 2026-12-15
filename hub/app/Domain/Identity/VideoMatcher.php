<?php

namespace App\Domain\Identity;

use App\Models\Video;
use App\Models\VideoIdentifier;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;

/**
 * Finds videos from whatever identifiers a client has, and links new identifiers to a confirmed match.
 *
 * Input shape: {urls?: string[], oshash?: string, imdb?: string, fingerprint?: {duration: int, hashes: int[]}}
 */
final class VideoMatcher
{
    public const CONFIRMED = 0.9;

    /**
     * @param  array<string, mixed>  $input
     * @return list<array{video_id: int, confidence: float, via: string, shift_s: float}>
     */
    public function lookup(array $input): array
    {
        $found = [];
        $keep = function (int $videoId, float $confidence, string $via, float $shift = 0.0) use (&$found): void {
            if (! isset($found[$videoId]) || $found[$videoId]['confidence'] < $confidence) {
                $found[$videoId] = ['video_id' => $videoId, 'confidence' => round($confidence, 3), 'via' => $via, 'shift_s' => $shift];
            }
        };

        foreach ($this->identifiers($input) as [$type, $value]) {
            $videoId = DB::table('video_identifiers')->where('type', $type)->where('value', $value)->value('video_id');
            if ($videoId !== null) {
                $keep((int) $videoId, match ($type) {
                    VideoIdentifier::OSHASH => 1.0,
                    VideoIdentifier::URL => 0.98,
                    default => 0.5,           // an IMDb id names a title, not a file
                }, match ($type) {
                    VideoIdentifier::OSHASH => 'oshash', VideoIdentifier::URL => 'url', default => 'imdb',
                });
            }
        }

        $fp = $input['fingerprint'] ?? null;
        if (is_array($fp) && ! empty($fp['hashes'])) {
            foreach ($this->fingerprintMatches((int) ($fp['duration'] ?? 0), array_map('intval', $fp['hashes'])) as $m) {
                $keep($m['video_id'], $m['similarity'], 'chromaprint', $m['shift_s']);
            }
        }

        $out = array_values($found);
        usort($out, fn (array $x, array $y) => $y['confidence'] <=> $x['confidence']);

        return $out;
    }

    /**
     * Looks the input up; on a confirmed match links the new identifiers (idempotent), otherwise creates the video.
     *
     * @param  array<string, mixed>  $input
     * @param  array{title: string, channel?: ?string, duration_s?: ?int}  $meta
     * @return array{video: Video, created: bool, matches: list<array{video_id: int, confidence: float, via: string, shift_s: float}>}
     */
    public function resolve(array $input, array $meta, ?int $userId = null): array
    {
        $matches = $this->lookup($input);
        $confirmed = array_values(array_filter($matches, fn (array $m) => $m['confidence'] >= self::CONFIRMED));

        return DB::transaction(function () use ($input, $meta, $userId, $matches, $confirmed) {
            $created = false;
            if ($confirmed !== []) {
                $video = Video::query()->findOrFail($confirmed[0]['video_id']);
            } else {
                $platform = Video::PLATFORM_OTHER;
                foreach ($input['urls'] ?? [] as $url) {
                    $n = UrlNormalizer::normalize((string) $url);
                    if ($n !== null && $n['platform'] !== Video::PLATFORM_OTHER) {
                        $platform = $n['platform'];
                        break;
                    }
                }
                if ($platform === Video::PLATFORM_OTHER && empty($input['urls']) && ! empty($input['oshash'])) {
                    $platform = Video::PLATFORM_FILE;
                }
                $video = Video::query()->create([
                    'title' => mb_substr($meta['title'], 0, 300), 'channel' => isset($meta['channel']) ? mb_substr($meta['channel'], 0, 150) : null,
                    'duration_s' => $meta['duration_s'] ?? ($input['fingerprint']['duration'] ?? null), 'platform' => $platform, 'created_by' => $userId,
                ]);
                $created = true;
            }

            $video = $this->link($video, $input, $created);

            return ['video' => $video, 'created' => $video->wasRecentlyCreated && $created, 'matches' => $matches];
        });
    }

    /**
     * Idempotently attaches identifiers and (a bounded number of) fingerprints. If a concurrent request already
     * claimed an identifier for another video, that video wins and ours is dropped when still empty.
     *
     * @param  array<string, mixed>  $input
     */
    public function link(Video $video, array $input, bool $fresh = false): Video
    {
        $rows = array_map(fn (array $p) => ['video_id' => $video->id, 'type' => $p[0], 'value' => $p[1]], $this->identifiers($input));
        if ($rows !== []) {
            DB::table('video_identifiers')->insertOrIgnore($rows);
        }
        if ($fresh && $rows !== []) {
            $owner = DB::table('video_identifiers')->where('type', $rows[0]['type'])->where('value', $rows[0]['value'])->value('video_id');
            if ($owner !== null && (int) $owner !== $video->id) {
                $video->delete();   // lost the race: another request created the same video first

                return Video::query()->findOrFail($owner);
            }
        }
        $fp = $input['fingerprint'] ?? null;
        if (is_array($fp) && ! empty($fp['hashes'])) {
            $this->storeFingerprint($video, (int) ($fp['duration'] ?? 0), array_map('intval', $fp['hashes']));
        }

        return $video;
    }

    /**
     * @param  list<int>  $hashes
     */
    public function storeFingerprint(Video $video, int $duration, array $hashes): void
    {
        $cfg = config('hub.identity');
        if ($duration <= 0 || count($hashes) < $cfg['min_overlap']) {
            return;
        }
        // Keep a few diverse fingerprints per video; skip one that an existing fingerprint already explains.
        $existing = DB::table('fingerprints')->where('video_id', $video->id)->get(['id', 'data']);
        if ($existing->count() >= 4) {
            return;
        }
        foreach ($existing as $row) {
            $best = Chromaprint::bestMatch($hashes, Chromaprint::unpack(Bin::r($row->data)), 0);
            if ($best['similarity'] >= 0.95) {
                return;
            }
        }
        $id = DB::table('fingerprints')->insertGetId(['video_id' => $video->id, 'duration_s' => $duration, 'data' => Bin::w(Chromaprint::pack($hashes))]);
        $bucket = intdiv($duration, $cfg['duration_bucket_s']);
        $rows = array_map(fn (int $h) => ['bucket' => $bucket, 'prefix' => Chromaprint::signed($h), 'fingerprint_id' => $id],
            array_keys(array_flip(array_slice($hashes, 0, $cfg['index_hashes']))));
        foreach (array_chunk($rows, 200) as $chunk) {
            DB::table('fingerprint_index')->insertOrIgnore($chunk);
        }
    }

    /**
     * @param  list<int>  $hashes
     * @return list<array{video_id: int, similarity: float, shift_s: float}>
     */
    private function fingerprintMatches(int $duration, array $hashes): array
    {
        $cfg = config('hub.identity');
        if ($duration <= 0 || count($hashes) < $cfg['min_overlap']) {
            return [];
        }
        $bucket = intdiv($duration, $cfg['duration_bucket_s']);
        $probe = array_keys(array_flip(array_slice($hashes, 0, $cfg['query_hashes'])));
        $hits = [];
        foreach (array_chunk($probe, 400) as $chunk) {
            $rows = DB::table('fingerprint_index')->whereBetween('bucket', [$bucket - 1, $bucket + 1])->whereIn('prefix', array_map(Chromaprint::signed(...), $chunk))
                ->groupBy('fingerprint_id')->selectRaw('fingerprint_id, count(*) as n')->get();
            foreach ($rows as $r) {
                $hits[$r->fingerprint_id] = ($hits[$r->fingerprint_id] ?? 0) + $r->n;
            }
        }
        arsort($hits);
        $out = [];
        $diff = $cfg['max_duration_diff'];
        $candidates = DB::table('fingerprints')->whereIn('id', array_slice(array_keys($hits), 0, $cfg['max_candidates']))
            ->whereBetween('duration_s', [$duration - $diff, $duration + $diff])->get();
        foreach ($candidates as $c) {
            $best = Chromaprint::bestMatch($hashes, Chromaprint::unpack(Bin::r($c->data)));
            if ($best['similarity'] >= $cfg['threshold']) {
                $out[] = ['video_id' => (int) $c->video_id, 'similarity' => $best['similarity'], 'shift_s' => Chromaprint::shiftSeconds($best['offset'])];
            }
        }

        return $out;
    }

    /**
     * @param  array<string, mixed>  $input
     * @return list<array{0: int, 1: string}>
     */
    private function identifiers(array $input): array
    {
        $out = [];
        foreach (array_slice((array) ($input['urls'] ?? []), 0, config('hub.limits.lookup_identifiers')) as $url) {
            $n = is_string($url) ? UrlNormalizer::normalize($url) : null;
            if ($n !== null) {
                $out[] = [VideoIdentifier::URL, $n['key']];
            }
        }
        if (! empty($input['oshash']) && preg_match('/^[0-9a-f]{16}$/i', (string) $input['oshash'])) {
            $out[] = [VideoIdentifier::OSHASH, strtolower((string) $input['oshash'])];
        }
        if (! empty($input['imdb']) && preg_match('/^tt\d{6,10}$/', (string) $input['imdb'])) {
            $out[] = [VideoIdentifier::IMDB, (string) $input['imdb']];
        }

        return $out;
    }
}
