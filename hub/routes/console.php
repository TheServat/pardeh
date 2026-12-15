<?php

use App\Domain\Content\BlobStore;
use App\Domain\Content\Counters;
use App\Domain\Content\RevisionService;
use App\Domain\Library\LibraryService;
use App\Domain\Messenger\LoginRequests;
use App\Domain\Releases\MirrorAssets;
use App\Domain\Releases\ReleaseSync;
use App\Domain\Sync\SyncService;
use App\Http\Middleware\Idempotent;
use App\Models\Revision;
use App\Support\CloudflareRanges;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schedule;

// Everything async runs from the scheduler (`php artisan schedule:work`, or cron `schedule:run` on shared hosting).
Schedule::call(fn () => app(Counters::class)->rollup(30))->dailyAt('03:10')->name('counters-rollup')->onOneServer();
Schedule::call(fn () => app(BlobStore::class)->purgeOrphans(24))->dailyAt('03:20')->name('blob-purge')->onOneServer();
Schedule::call(fn () => app(SyncService::class)->compactTombstones())->dailyAt('03:30')->name('sync-tombstones')->onOneServer();
Schedule::call(fn () => app(LibraryService::class)->compactTombstones())->dailyAt('03:40')->name('library-tombstones')->onOneServer();
Schedule::call(fn () => DB::table('idempotency_keys')->where('created_at', '<', now()->subDays(2))->delete())->hourly()->name('idempotency-purge');
Schedule::call(fn () => DB::table('idempotency_keys')->whereNull('status')->where('created_at', '<', now()->subMinutes(Idempotent::PENDING_TTL_MINUTES))->delete())->everyFiveMinutes()->name('idempotency-pending-purge');
Schedule::call(fn () => DB::table('device_codes')->where('expires_at', '<', now()->subDay())->delete())->hourly()->name('device-codes-purge');
Schedule::call(fn () => CloudflareRanges::refresh())->weekly()->name('cloudflare-ips');
Schedule::call(function (): void {
    // Optional retention (off by default): prune dead-end forks without votes older than N days.
    $days = (int) config('hub.content.compact_after_days');
    if ($days <= 0) {
        return;
    }
    $svc = app(RevisionService::class);
    foreach (Revision::query()->where('created_at', '<', now()->subDays($days))->where('stars_count', 0)->orderByDesc('id')->limit(500)->get() as $rev) {
        $svc->pruneLeaf($rev);
    }
})->dailyAt('04:00')->name('fork-retention')->onOneServer();

// Downloads: pull releases from GitHub (the last known copy is kept on failure), then mirror verified files if enabled.
Schedule::call(fn () => app(ReleaseSync::class)->sync())->everyThirtyMinutes()->name('release-sync')->onOneServer()->withoutOverlapping();
Schedule::call(fn () => app(MirrorAssets::class)->run())->hourly()->name('release-mirror')->onOneServer()->withoutOverlapping();
Schedule::call(fn () => \App\Domain\Profile\UsernameService::prune())->hourly()->name('username-reservations-prune');
Schedule::call(fn () => LoginRequests::prune())->hourly()->name('messenger-prune');

// Leaderboard: the live update is queued by Points; this keeps closed periods and drift in order (and ledger rebuild nightly).
Schedule::command('social:aggregate')->everyTenMinutes()->name('leaderboard')->onOneServer()->withoutOverlapping();
Schedule::command('social:aggregate --rebuild --days=3')->dailyAt('03:50')->name('leaderboard-rebuild')->onOneServer()->withoutOverlapping();
