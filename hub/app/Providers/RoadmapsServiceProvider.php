<?php

namespace App\Providers;

use App\Domain\Roadmaps\RoadmapModeration;
use App\Domain\Roadmaps\RoadmapPointsSource;
use App\Domain\Roadmaps\ScannerRoadmapModeration;
use App\Social\RoadmapSource;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\ServiceProvider;

/** Wiring of the learning-roadmaps feature (kept apart from AppServiceProvider on purpose). */
class RoadmapsServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $this->app->bind(RoadmapModeration::class, ScannerRoadmapModeration::class);   // term lists of the moderation module
        $this->app->bind(RoadmapSource::class, RoadmapPointsSource::class);             // the leaderboard reads publish and learner facts from here
    }

    public function boot(): void
    {
        $ip = fn (Request $r): string => 'ip:'.$r->ip();
        RateLimiter::for('roadmap-suggest', fn (Request $r) => Limit::perMinute(40)->by($ip($r)));
        RateLimiter::for('roadmap-search', fn (Request $r) => Limit::perMinute(30)->by($ip($r)));
        RateLimiter::for('roadmap-progress', fn (Request $r) => [Limit::perMinute(120)->by('u:'.($r->user()?->getAuthIdentifier() ?? $r->ip())), Limit::perMinute(240)->by($ip($r))]);
        RateLimiter::for('roadmap-edit', fn (Request $r) => [Limit::perMinute(90)->by('u:'.($r->user()?->getAuthIdentifier() ?? $r->ip())), Limit::perMinute(200)->by($ip($r))]);
    }
}
