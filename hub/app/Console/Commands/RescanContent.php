<?php

namespace App\Console\Commands;

use App\Domain\Moderation\Scanner;
use App\Domain\Moderation\Subjects;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Throwable;

/**
 * (Re)scans public content in small batches with a pause between items, so it can run on the small server at any time.
 * Resumable: items already scanned under the current rules and layers are skipped, so after an interruption the same
 * command continues where it stopped (with --force, continue using --from=<last id>). One run at a time (cache lock).
 */
class RescanContent extends Command
{
    protected $signature = 'moderation:rescan {--type=* : video, revision, playlist or profile (default all)} {--batch=100} {--sleep=100 : milliseconds between items} {--limit=0 : stop after N items} {--from=0 : start after this id} {--force : rescan even if up to date} {--dry : only count}';

    protected $description = 'Scan public content with the moderation layers (low load, resumable, idempotent)';

    public function handle(Scanner $scanner): int
    {
        $lock = Cache::lock('moderation:rescan', 6 * 3600);
        if (! $lock->get()) {
            $this->warn('Another rescan is running.');

            return self::FAILURE;
        }
        try {
            $types = $this->option('type') ?: Subjects::TYPES;
            $done = 0;
            $limit = (int) $this->option('limit');
            foreach ($types as $type) {
                if (! in_array($type, Subjects::TYPES, true)) {
                    $this->error("Unknown type $type");

                    return self::INVALID;
                }
                $after = (int) $this->option('from');
                while (true) {
                    $ids = $this->candidates($type, $scanner->expectedSignature($type), $after, (int) $this->option('batch'));
                    if ($ids === []) {
                        break;
                    }
                    foreach ($ids as $id) {
                        $after = $id;
                        if ($this->option('dry')) {
                            $done++;

                            continue;
                        }
                        try {
                            $scanner->scan($type, $id, (bool) $this->option('force'));
                        } catch (Throwable $e) {
                            $this->warn("$type #$id: ".$e->getMessage());   // one bad item never stops the pass
                        }
                        $done++;
                        usleep(max(0, (int) $this->option('sleep')) * 1000);
                        if ($limit > 0 && $done >= $limit) {
                            break 3;
                        }
                    }
                }
                $this->info("$type: done (last id $after)");
            }
            $this->info(($this->option('dry') ? 'would scan ' : 'scanned ')."$done items");
        } finally {
            $lock->release();
        }

        return self::SUCCESS;
    }

    /** @return list<int> ids after `$after` that are public and not scanned under the current signature */
    private function candidates(string $type, string $signature, int $after, int $batch): array
    {
        $table = Subjects::TABLES[$type];
        $q = DB::table($table)->leftJoin('moderation_scans as s', fn ($j) => $j->on('s.subject_id', '=', $table.'.id')->where('s.subject_type', $type))
            ->where($table.'.id', '>', $after)->orderBy($table.'.id')->limit(max(1, min(1000, $batch)));
        match ($type) {
            'profile' => $q->whereNull('users.banned_at'),
            default => $q->whereNull($table.'.hidden_at'),
        };
        if (! $this->option('force')) {
            $q->where(fn ($w) => $w->whereNull('s.subject_id')->orWhere('s.signature', '!=', $signature));
        }

        return $q->pluck($table.'.id')->map(fn ($v) => (int) $v)->all();
    }
}
