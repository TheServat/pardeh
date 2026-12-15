<?php

namespace App\Console\Commands;

use App\Social\Leaderboard;
use App\Social\Points;
use Illuminate\Console\Command;

class AggregateLeaderboard extends Command
{
    protected $signature = 'social:aggregate {--rebuild : first rebuild the points ledger from revisions, votes, likes and roadmaps} {--days=40 : how far back the rebuild goes}';

    protected $description = 'Aggregate leaderboard points per Tehran day, week, month and all time (idempotent)';

    public function handle(Leaderboard $leaderboard): int
    {
        if ($this->option('rebuild')) {
            $this->info('ledger events checked: '.Points::rebuild((int) $this->option('days')));
        }
        $leaderboard->aggregateAll();
        $this->info('leaderboard updated');

        return self::SUCCESS;
    }
}
