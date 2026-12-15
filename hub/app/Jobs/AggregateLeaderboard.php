<?php

namespace App\Jobs;

use App\Social\Leaderboard;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Queue\Middleware\WithoutOverlapping;

/** Refreshes the stored leaderboard of the current periods. Idempotent: it rebuilds rows from the ledger. */
class AggregateLeaderboard implements ShouldQueue
{
    use Queueable;

    public int $tries = 2;

    /** @return list<object> */
    public function middleware(): array
    {
        return [(new WithoutOverlapping('leaderboard'))->dontRelease()->expireAfter(120)];
    }

    public function handle(Leaderboard $leaderboard): void
    {
        $leaderboard->aggregateAll(false);
    }
}
