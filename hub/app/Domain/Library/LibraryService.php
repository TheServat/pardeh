<?php

namespace App\Domain\Library;

use App\Domain\Content\CueFormat;
use App\Domain\Content\SubtitleParser;
use App\Domain\Sync\Hlc;
use App\Support\Bin;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;

/**
 * A user's private library: subtitle tracks (and the video metadata around them) for YouTube videos, synced between
 * their own devices. Never public, never part of community sharing. Every query is scoped by user id, so another
 * user's data simply does not exist for the caller.
 *
 * Concurrency: each write takes the row lock on the user's `sync_counters` row (the same one SyncService uses), so
 * writes of one user serialise and `server_seq` is monotonic. Conflicts resolve last-writer-wins by (hlc, device_id);
 * a retry with the same (hlc, device_id) is a no-op, so every PUT is idempotent.
 */
final class LibraryService
{
    /** HLC of a video row created only because a track arrived first; any real video write beats it. */
    private const STUB_HLC = '000000000000000.00000';

    /**
     * @param  array<string, mixed>|null  $video  title, channel, duration_s, thumbnail_url, languages, active, position_s, watched
     * @return array{result: string, server_seq: int, hlc: string, device_id: string}
     */
    public function putVideo(int $userId, string $ytId, string $deviceId, string $hlc, bool $deleted, ?array $video): array
    {
        $this->assertHlc($hlc);

        return DB::transaction(function () use ($userId, $ytId, $deviceId, $hlc, $deleted, $video): array {
            $counter = $this->lockCounter($userId);
            $existing = DB::table('private_videos')->where(['user_id' => $userId, 'yt_id' => $ytId])->first();
            if ($existing !== null) {
                if ($existing->hlc === $hlc && $existing->device_id === $deviceId) {
                    return $this->outcome('duplicate', $existing);
                }
                if (! Hlc::wins($hlc, $deviceId, $existing->hlc, $existing->device_id)) {
                    return $this->outcome('stale', $existing);
                }
            }
            $seq = (int) $counter->seq + 1;
            $bytes = (int) $counter->library_bytes;
            $row = ['hlc' => $hlc, 'device_id' => $deviceId, 'deleted' => $deleted, 'server_seq' => $seq, 'updated_at' => now()];
            $v = $deleted ? [] : ($video ?? []);
            $row += [
                'title' => $v['title'] ?? null, 'channel' => $v['channel'] ?? null, 'duration_s' => $v['duration_s'] ?? null,
                'thumbnail_url' => $v['thumbnail_url'] ?? null,
                'languages' => isset($v['languages']) ? json_encode(array_values($v['languages'])) : null,
                'active' => isset($v['active']) ? json_encode((object) $v['active']) : null,
                'position_s' => $v['position_s'] ?? null, 'watched' => $v['watched'] ?? null,
            ];
            if ($existing === null) {
                DB::table('private_videos')->insert($row + ['user_id' => $userId, 'yt_id' => $ytId]);
            } else {
                DB::table('private_videos')->where('id', $existing->id)->update($row);
            }
            if ($deleted) {
                $bytes -= $this->tombstoneTracks($userId, $ytId, $hlc, $deviceId, $seq);
            }
            $this->saveCounter($userId, $seq, $bytes);

            return ['result' => 'accepted', 'server_seq' => $seq, 'hlc' => $hlc, 'device_id' => $deviceId];
        });
    }

    /**
     * @param  array<string, mixed>  $meta
     * @return array{result: string, server_seq: int, hlc: string, device_id: string, size: int}
     */
    public function putTrack(int $userId, string $ytId, string $lang, string $trackId, string $deviceId, string $hlc, bool $deleted, ?string $content, array $meta): array
    {
        $this->assertHlc($hlc);
        $gz = null;
        $hash = null;
        if (! $deleted) {
            $vtt = $this->canonical((string) $content);
            $hash = hash('sha256', $vtt);
            $gz = (string) gzencode($vtt, 9);
        }
        $size = $gz === null ? 0 : strlen($gz);
        $metaJson = $meta === [] ? null : json_encode($meta, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);

        return DB::transaction(function () use ($userId, $ytId, $lang, $trackId, $deviceId, $hlc, $deleted, $gz, $hash, $size, $metaJson): array {
            $counter = $this->lockCounter($userId);
            $video = DB::table('private_videos')->where(['user_id' => $userId, 'yt_id' => $ytId])->first();
            if ($video !== null && $video->deleted && ! Hlc::wins($hlc, $deviceId, $video->hlc, $video->device_id)) {
                return $this->outcome('stale', $video) + ['size' => 0];   // the video was deleted after this track was written
            }
            $key = ['user_id' => $userId, 'yt_id' => $ytId, 'lang' => $lang, 'track_id' => $trackId];
            $existing = DB::table('private_tracks')->where($key)->first();
            if ($existing !== null) {
                if ($existing->hlc === $hlc && $existing->device_id === $deviceId) {
                    return $this->outcome('duplicate', $existing) + ['size' => (int) $existing->size];
                }
                if (! Hlc::wins($hlc, $deviceId, $existing->hlc, $existing->device_id)) {
                    return $this->outcome('stale', $existing) + ['size' => (int) $existing->size];
                }
            }
            $bytes = (int) $counter->library_bytes - (int) ($existing->size ?? 0) + $size;
            if ($size > (int) ($existing->size ?? 0) && $bytes > (int) config('hub.library.quota_bytes')) {
                throw new LibraryQuotaExceeded('Your private library is full ('.round(config('hub.library.quota_bytes') / 1048576, 1).' MB). Delete tracks you no longer need.');
            }
            $seq = (int) $counter->seq + 1;
            $row = ['hlc' => $hlc, 'device_id' => $deviceId, 'deleted' => $deleted, 'content' => $gz === null ? null : Bin::w($gz), 'content_hash' => $hash,
                'size' => $size, 'meta' => $deleted ? null : $metaJson, 'server_seq' => $seq, 'updated_at' => now()];
            if ($existing === null) {
                DB::table('private_tracks')->insert($row + $key);
            } else {
                DB::table('private_tracks')->where('id', $existing->id)->update($row);
            }
            if ($video === null) {
                DB::table('private_videos')->insert(['user_id' => $userId, 'yt_id' => $ytId, 'hlc' => self::STUB_HLC, 'device_id' => '', 'deleted' => false, 'server_seq' => $seq, 'updated_at' => now()]);
            } else {
                // A track newer than the video's tombstone brings the video back (metadata stays empty until a device writes it).
                DB::table('private_videos')->where('id', $video->id)->update(['server_seq' => $seq, 'deleted' => false, 'updated_at' => now()]);
            }
            $this->saveCounter($userId, $seq, $bytes);

            return ['result' => 'accepted', 'server_seq' => $seq, 'hlc' => $hlc, 'device_id' => $deviceId, 'size' => $size];
        });
    }

    /**
     * Videos changed after `$since`, oldest change first (keyset on server_seq), each with its track summaries.
     *
     * @return array{items: list<array<string, mixed>>, cursor: int, has_more: bool, full_resync_required: bool}
     */
    public function pull(int $userId, int $since, int $limit): array
    {
        $limit = max(1, min(200, $limit));
        $counter = DB::table('sync_counters')->where('user_id', $userId)->first();
        if ($counter !== null && $since > 0 && $since < (int) $counter->library_compacted_seq) {
            return ['items' => [], 'cursor' => $since, 'has_more' => false, 'full_resync_required' => true];
        }
        $rows = DB::table('private_videos')->where('user_id', $userId)->where('server_seq', '>', $since)->orderBy('server_seq')->limit($limit + 1)->get();
        $more = $rows->count() > $limit;
        $rows = $rows->take($limit)->values();
        $tracks = $rows->isEmpty() ? collect() : DB::table('private_tracks')->where('user_id', $userId)->whereIn('yt_id', $rows->pluck('yt_id')->all())
            ->orderBy('lang')->orderBy('track_id')->get(['yt_id', 'lang', 'track_id', 'hlc', 'device_id', 'deleted', 'size', 'meta', 'server_seq', 'updated_at'])->groupBy('yt_id');
        $items = $rows->map(fn ($r) => [
            'yt_id' => $r->yt_id, 'server_seq' => (int) $r->server_seq, 'hlc' => $r->hlc, 'device_id' => $r->device_id, 'deleted' => (bool) $r->deleted,
            'video' => $r->deleted ? null : $this->videoShape($r), 'updated_at' => $this->iso($r->updated_at),
            'tracks' => ($tracks[$r->yt_id] ?? collect())->map(fn ($t) => [
                'lang' => $t->lang, 'track_id' => $t->track_id, 'hlc' => $t->hlc, 'device_id' => $t->device_id, 'deleted' => (bool) $t->deleted, 'size' => (int) $t->size,
                'meta' => $t->meta === null ? null : json_decode((string) $t->meta, true), 'server_seq' => (int) $t->server_seq, 'updated_at' => $this->iso($t->updated_at),
            ])->values()->all(),
        ])->all();

        return ['items' => $items, 'cursor' => $rows->isEmpty() ? $since : (int) $rows->last()->server_seq, 'has_more' => $more, 'full_resync_required' => false];
    }

    /** @return array{vtt: string, hash: string, hlc: string, device_id: string}|null null when absent or deleted */
    public function track(int $userId, string $ytId, string $lang, string $trackId): ?array
    {
        $t = DB::table('private_tracks')->where(['user_id' => $userId, 'yt_id' => $ytId, 'lang' => $lang, 'track_id' => $trackId, 'deleted' => false])->first();
        if ($t === null || $t->content === null) {
            return null;
        }

        return ['vtt' => (string) gzdecode(Bin::r($t->content)), 'hash' => (string) $t->content_hash, 'hlc' => $t->hlc, 'device_id' => $t->device_id];
    }

    /** Purges tombstones older than the retention window; clients behind the purge point must pull from 0. */
    public function compactTombstones(?int $days = null): int
    {
        $days ??= (int) config('hub.sync.tombstone_days');
        $cutoff = now()->subDays($days);
        $total = 0;
        $users = DB::table('private_tracks')->where('deleted', true)->where('updated_at', '<', $cutoff)->pluck('user_id')
            ->merge(DB::table('private_videos')->where('deleted', true)->where('updated_at', '<', $cutoff)->pluck('user_id'))->unique();
        foreach ($users as $userId) {
            $total += DB::transaction(function () use ($userId, $cutoff): int {
                DB::table('sync_counters')->where('user_id', $userId)->lockForUpdate()->first();
                $max = 0;
                $n = 0;
                foreach (['private_tracks', 'private_videos'] as $table) {
                    $q = DB::table($table)->where('user_id', $userId)->where('deleted', true)->where('updated_at', '<', $cutoff);
                    $max = max($max, (int) $q->max('server_seq'));
                    $n += (clone $q)->delete();
                }
                if ($n > 0) {
                    DB::table('sync_counters')->where('user_id', $userId)->update(['library_compacted_seq' => DB::raw('case when library_compacted_seq > '.$max.' then library_compacted_seq else '.$max.' end')]);
                }

                return $n;
            });
        }

        return $total;
    }

    /** Canonical WebVTT from untrusted WebVTT/SRT (also bounds the size). */
    private function canonical(string $raw): string
    {
        return CueFormat::toVtt(SubtitleParser::parse($raw, (int) config('hub.library.max_content_bytes')));
    }

    private function assertHlc(string $hlc): void
    {
        if (! Hlc::valid($hlc) || Hlc::wallMs($hlc) > (int) (microtime(true) * 1000) + 86_400_000) {
            throw new InvalidLibraryWrite('The clock stamp is malformed or more than a day in the future.');
        }
    }

    private function lockCounter(int $userId): object
    {
        DB::table('sync_counters')->insertOrIgnore(['user_id' => $userId]);

        return DB::table('sync_counters')->where('user_id', $userId)->lockForUpdate()->first();
    }

    private function saveCounter(int $userId, int $seq, int $bytes): void
    {
        DB::table('sync_counters')->where('user_id', $userId)->update(['seq' => $seq, 'library_bytes' => max(0, $bytes)]);
    }

    /** Tombstones every live track of a deleted video that is older than the deletion; returns the bytes freed. */
    private function tombstoneTracks(int $userId, string $ytId, string $hlc, string $deviceId, int $seq): int
    {
        $freed = 0;
        foreach (DB::table('private_tracks')->where(['user_id' => $userId, 'yt_id' => $ytId, 'deleted' => false])->get() as $t) {
            if (Hlc::wins($hlc, $deviceId, $t->hlc, $t->device_id)) {
                DB::table('private_tracks')->where('id', $t->id)->update(['deleted' => true, 'content' => null, 'content_hash' => null, 'size' => 0, 'meta' => null,
                    'hlc' => $hlc, 'device_id' => $deviceId, 'server_seq' => $seq, 'updated_at' => now()]);
                $freed += (int) $t->size;
            }
        }

        return $freed;
    }

    /** @return array{result: string, server_seq: int, hlc: string, device_id: string} */
    private function outcome(string $result, object $stored): array
    {
        return ['result' => $result, 'server_seq' => (int) $stored->server_seq, 'hlc' => $stored->hlc, 'device_id' => $stored->device_id];
    }

    /** @return array<string, mixed> */
    private function videoShape(object $r): array
    {
        return ['title' => $r->title, 'channel' => $r->channel, 'duration_s' => $r->duration_s === null ? null : (int) $r->duration_s, 'thumbnail_url' => $r->thumbnail_url,
            'languages' => $r->languages === null ? [] : json_decode((string) $r->languages, true), 'active' => $r->active === null ? (object) [] : json_decode((string) $r->active, false),
            'position_s' => $r->position_s === null ? null : (float) $r->position_s, 'watched' => $r->watched === null ? null : (bool) $r->watched];
    }

    private function iso(mixed $t): ?string
    {
        return $t === null ? null : Carbon::parse($t)->toIso8601String();
    }
}
