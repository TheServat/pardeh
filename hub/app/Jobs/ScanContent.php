<?php

namespace App\Jobs;

use App\Domain\Moderation\Scanner;
use App\Domain\Moderation\Subjects;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Queue\Middleware\WithoutOverlapping;

/**
 * Scans one public item. Safe to run twice and to run late: the scanner skips unchanged content and drops results for content
 * that changed meanwhile. Two jobs for the same item never overlap.
 */
class ScanContent implements ShouldQueue
{
    use Queueable;

    public int $tries = 3;

    /** @var list<int> */
    public array $backoff = [30, 300];

    public function __construct(public readonly string $type, public readonly int $id)
    {
        $this->onQueue((string) config('moderation.queue'));
    }

    /** Queues a scan after the surrounding transaction commits. Unknown types (anything private) are ignored. */
    public static function for(string $type, int $id): void
    {
        if (in_array($type, Subjects::TYPES, true)) {
            self::dispatch($type, $id)->afterCommit();
        }
    }

    /** @return list<object> */
    public function middleware(): array
    {
        return [(new WithoutOverlapping($this->type.':'.$this->id))->releaseAfter(30)->expireAfter(300)];
    }

    public function handle(Scanner $scanner): void
    {
        $scanner->scan($this->type, $this->id);
    }
}
