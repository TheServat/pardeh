<?php

namespace App\Domain\Sync;

use App\Models\Device;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use InvalidArgumentException;

/**
 * Per-user private record sync. A push is one transaction that holds a row lock on the user's counter, so concurrent
 * pushes serialise and server_seq is strictly monotonic. Conflicts resolve last-writer-wins by (HLC, device id).
 */
final class SyncService
{
    /**
     * @param  list<array<string, mixed>>  $changes  each: collection, record_id, data (object|null), deleted?, hlc
     * @return array{accepted: list<array<string, mixed>>, rejected: list<array<string, mixed>>, cursor: int}
     */
    public function push(int $userId, string $deviceId, array $changes): array
    {
        $cfg = config('hub.sync');
        if (count($changes) > $cfg['max_batch']) {
            throw new InvalidArgumentException('Too many changes in one push.');
        }

        return DB::transaction(function () use ($userId, $deviceId, $changes, $cfg): array {
            DB::table('sync_counters')->insertOrIgnore(['user_id' => $userId]);
            $counter = DB::table('sync_counters')->where('user_id', $userId)->lockForUpdate()->first();
            $seq = (int) $counter->seq;
            $bytes = (int) $counter->bytes;
            $accepted = [];
            $rejected = [];
            $maxWall = (int) (microtime(true) * 1000) + 86_400_000;
            $reject = function (array $c, string $reason, ?string $detail = null) use (&$rejected): void {
                $rejected[] = ['collection' => $c['collection'] ?? null, 'record_id' => $c['record_id'] ?? null, 'reason' => $reason] + ($detail !== null ? ['detail' => $detail] : []);
            };

            foreach ($changes as $c) {
                $collection = (string) ($c['collection'] ?? '');
                $recordId = (string) ($c['record_id'] ?? '');
                $hlc = (string) ($c['hlc'] ?? '');
                $deleted = (bool) ($c['deleted'] ?? false);
                if (! Str::isUuid($recordId)) {
                    $reject($c, 'invalid', 'record_id must be a UUID.');

                    continue;
                }
                if (! in_array($collection, $cfg['collections'], true)) {
                    $reject($c, 'unknown_collection');

                    continue;
                }
                if (! Hlc::valid($hlc) || Hlc::wallMs($hlc) > $maxWall) {
                    $reject($c, 'invalid_hlc', 'The clock stamp is malformed or more than a day in the future.');

                    continue;
                }
                $payload = null;
                if (! $deleted) {
                    $data = $c['data'] ?? null;
                    $error = is_array($data) ? SyncSchemas::validate($collection, $data) : 'data must be an object';
                    if ($error !== null) {
                        $reject($c, 'invalid', $error);

                        continue;
                    }
                    $json = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
                    if (strlen($json) > $cfg['max_record_bytes']) {
                        $reject($c, 'too_large', 'A record may be at most '.$cfg['max_record_bytes'].' bytes.');

                        continue;
                    }
                    $payload = (string) gzencode($json, 9);
                } elseif (in_array($collection, SyncSchemas::APPEND_ONLY, true)) {
                    $reject($c, 'immutable', 'Events in this collection cannot be deleted.');

                    continue;
                }

                $existing = DB::table('sync_records')->where(['user_id' => $userId, 'collection' => $collection, 'record_id' => $recordId])->first(['id', 'hlc', 'device_id', 'size', 'server_seq']);
                if ($existing !== null) {
                    if (in_array($collection, SyncSchemas::APPEND_ONLY, true) || ($existing->hlc === $hlc && $existing->device_id === $deviceId)) {
                        // A retry or a duplicate event: already stored, nothing to do (idempotent).
                        $accepted[] = ['collection' => $collection, 'record_id' => $recordId, 'server_seq' => (int) $existing->server_seq, 'duplicate' => true];

                        continue;
                    }
                    if (! Hlc::wins($hlc, $deviceId, $existing->hlc, $existing->device_id)) {
                        $reject($c, 'stale', 'A newer version exists; pull to receive it.');

                        continue;
                    }
                }
                $size = $payload === null ? 0 : strlen($payload);
                $previous = (int) ($existing->size ?? 0);
                $newBytes = $bytes - $previous + $size;
                if ($size > $previous && $newBytes > $cfg['quota_bytes']) {
                    $reject($c, 'quota_exceeded', 'Your sync storage is full ('.(int) ($cfg['quota_bytes'] / 1048576).' MB). Delete data you no longer need.');

                    continue;
                }
                $bytes = $newBytes;
                $seq++;
                $row = ['data' => $payload === null ? null : Bin::w($payload), 'hlc' => $hlc, 'device_id' => $deviceId, 'deleted' => $deleted, 'server_seq' => $seq, 'size' => $size, 'updated_at' => now()];
                if ($existing === null) {
                    DB::table('sync_records')->insert($row + ['user_id' => $userId, 'collection' => $collection, 'record_id' => $recordId]);
                } else {
                    DB::table('sync_records')->where('id', $existing->id)->update($row);
                }
                $accepted[] = ['collection' => $collection, 'record_id' => $recordId, 'server_seq' => $seq];
            }
            DB::table('sync_counters')->where('user_id', $userId)->update(['seq' => $seq, 'bytes' => $bytes]);

            return ['accepted' => $accepted, 'rejected' => $rejected, 'cursor' => $seq];
        });
    }

    /**
     * Changes after `$since`, oldest first (keyset on server_seq), tombstones included.
     *
     * @return array{changes: list<array<string, mixed>>, cursor: int, has_more: bool, full_resync_required: bool}
     */
    public function pull(int $userId, int $since, int $limit = 200): array
    {
        $limit = max(1, min(500, $limit));
        $counter = DB::table('sync_counters')->where('user_id', $userId)->first();
        if ($counter !== null && $since > 0 && $since < (int) $counter->compacted_seq) {
            return ['changes' => [], 'cursor' => $since, 'has_more' => false, 'full_resync_required' => true];
        }
        $rows = DB::table('sync_records')->where('user_id', $userId)->where('server_seq', '>', $since)->orderBy('server_seq')->limit($limit + 1)->get();
        $more = $rows->count() > $limit;
        $rows = $rows->take($limit);
        $changes = $rows->map(fn ($r) => [
            'collection' => $r->collection, 'record_id' => $r->record_id, 'deleted' => (bool) $r->deleted, 'hlc' => $r->hlc, 'device_id' => $r->device_id,
            'server_seq' => (int) $r->server_seq, 'data' => $r->data === null ? null : json_decode((string) gzdecode(Bin::r($r->data)), true),
        ])->values()->all();
        $cursor = $changes === [] ? $since : (int) $rows->last()->server_seq;

        return ['changes' => $changes, 'cursor' => $cursor, 'has_more' => $more, 'full_resync_required' => false];
    }

    /** @return array{cursor: int, bytes: int, quota_bytes: int, compacted_seq: int} */
    public function status(int $userId): array
    {
        $c = DB::table('sync_counters')->where('user_id', $userId)->first();

        return ['cursor' => (int) ($c->seq ?? 0), 'bytes' => (int) ($c->bytes ?? 0), 'quota_bytes' => (int) config('hub.sync.quota_bytes'), 'compacted_seq' => (int) ($c->compacted_seq ?? 0)];
    }

    /** Marks the calling device as just synced (at most once a minute per device). */
    public function touchDevice(int $userId, ?int $tokenId): void
    {
        if ($tokenId === null) {
            return;
        }
        Device::query()->where('user_id', $userId)->where('token_id', $tokenId)
            ->where(fn ($q) => $q->whereNull('last_sync_at')->orWhere('last_sync_at', '<', now()->subMinute()))->update(['last_sync_at' => now()]);
    }

    /** Purges tombstones older than the retention window; clients behind the purge point must fully resync. */
    public function compactTombstones(?int $days = null): int
    {
        $days ??= (int) config('hub.sync.tombstone_days');
        $total = 0;
        $users = DB::table('sync_records')->where('deleted', true)->where('updated_at', '<', now()->subDays($days))->distinct()->pluck('user_id');
        foreach ($users as $userId) {
            $total += DB::transaction(function () use ($userId, $days): int {
                DB::table('sync_counters')->where('user_id', $userId)->lockForUpdate()->first();
                $q = DB::table('sync_records')->where('user_id', $userId)->where('deleted', true)->where('updated_at', '<', now()->subDays($days));
                $max = (int) $q->max('server_seq');
                $n = (clone $q)->delete();
                if ($n > 0) {
                    DB::table('sync_counters')->where('user_id', $userId)->update(['compacted_seq' => DB::raw('case when compacted_seq > '.$max.' then compacted_seq else '.$max.' end')]);
                }

                return $n;
            });
        }

        return $total;
    }
}
