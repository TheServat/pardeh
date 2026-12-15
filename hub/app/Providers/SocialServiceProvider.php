<?php

namespace App\Providers;

use App\Domain\Content\DefaultRevisionChanged;
use App\Domain\Roadmaps\RoadmapPublished;
use App\Domain\Roadmaps\RoadmapSubject;
use App\Jobs\ScanContent;
use App\Social\Events\RoadmapChanged;
use App\Social\NullRoadmapSource;
use App\Social\Points;
use App\Social\Registry;
use App\Social\RoadmapSource;
use App\Social\Subjects\Content;
use App\Social\Visibility;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Facades\View;
use Illuminate\Support\ServiceProvider;

/** Wires the social module: the built-in subjects, the points listeners, rate limits and the (replaceable) roadmap source. */
class SocialServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $this->app->bindIf(RoadmapSource::class, NullRoadmapSource::class);
    }

    public function boot(): void
    {
        foreach (['revision', 'playlist', 'video', 'profile'] as $type) {
            Registry::register(new Content($type));
        }
        Event::listen(DefaultRevisionChanged::class, [Points::class, 'onDefaultChanged']);
        Registry::register(app(RoadmapSubject::class));   // reactions, comments, notifications and reports for learning roadmaps
        // Publishing, editing, hiding, deleting and a learner starting or completing all recompute the roadmap's ledger rows (idempotent,
        // keyed per user/kind/roadmap/learner) and queue a moderation scan of its text (skipped when nothing changed).
        Event::listen(RoadmapPublished::class, fn (RoadmapPublished $e) => Points::roadmap($e->roadmapId));
        Event::listen(RoadmapChanged::class, [Points::class, 'roadmap']);
        Event::listen(RoadmapChanged::class, fn (RoadmapChanged $e) => ScanContent::for('roadmap', $e->roadmapId));

        $who = fn (Request $r): string => (string) ($r->user()?->getAuthIdentifier() ?? $r->ip());
        RateLimiter::for('social', fn (Request $r) => [Limit::perMinute(90)->by('soc:'.$who($r)), Limit::perMinute(240)->by('soc-ip:'.$r->ip())]);
        RateLimiter::for('community-comments', fn (Request $r) => [Limit::perMinute((int) config('social.comment_rate.per_minute'))->by('com:'.$who($r)), Limit::perHour((int) config('social.comment_rate.per_hour'))->by('comh:'.$who($r))]);
        RateLimiter::for('community-report', fn (Request $r) => [Limit::perHour((int) config('social.report_rate.per_hour'))->by('rep:'.$who($r)), Limit::perHour(30)->by('rep-ip:'.$r->ip())]);

        // "My shared work" on the account page: the user's own public items.
        View::composer('community.account-panel', function ($view): void {
            $user = auth()->user();
            $view->with('shared', ['revisions' => Visibility::revisions()->where('r.user_id', $user->id)->orderByDesc('r.id')->limit(30)->get(['r.id', 'r.created_at', 't.language', 'v.title']),
                'hiddenCount' => DB::table('revisions')->where('user_id', $user->id)->whereNotNull('hidden_at')->count(),
                'playlists' => DB::table('playlists')->where('user_id', $user->id)->whereNull('hidden_at')->orderByDesc('id')->limit(30)->get(['id', 'title', 'items_count']),
                'bio' => DB::table('social_profiles')->where('user_id', $user->id)->value('bio')]);
        });
    }
}
