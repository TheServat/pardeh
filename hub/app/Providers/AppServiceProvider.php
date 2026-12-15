<?php

namespace App\Providers;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Captcha\KelidCaptcha;
use App\Domain\Content\DefaultRevisionChanged;
use App\Domain\Profile\ImageScreen;
use App\Domain\Profile\PolicyImageScreen;
use App\Domain\Profile\TermScreen;
use App\Domain\Search\SearchIndex;
use App\Domain\Search\SearchIndexer;
use App\Domain\Search\SearchIndexFactory;
use App\Jobs\ScanContent;
use App\Models\User;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Contracts\Foundation\Application;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\ServiceProvider;
use RuntimeException;

class AppServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        self::refuseDebugInProduction($this->app);
        $this->app->singleton(CaptchaVerifier::class, KelidCaptcha::class);
        $this->app->singleton(TermScreen::class, \App\Domain\Moderation\UsernameTermScreen::class);   // usernames follow the moderation term lists
        $this->app->singleton(ImageScreen::class, PolicyImageScreen::class);
        $this->app->singleton(SearchIndex::class, fn () => SearchIndexFactory::make());
    }

    /** A production process never runs with APP_DEBUG=true (stack traces and environment would leak). */
    public static function refuseDebugInProduction(Application $app): void
    {
        if ($app->isProduction() && $app['config']->get('app.debug')) {
            throw new RuntimeException('APP_DEBUG must be false when APP_ENV=production. Refusing to boot.');
        }
    }

    public function boot(): void
    {
        // The search index follows default-revision changes inside the same transaction.
        Event::listen(DefaultRevisionChanged::class, [SearchIndexer::class, 'handle']);
        // A new account or a changed display name is public text: queue it for the moderation scanner.
        User::saved(function (User $u): void {
            if ($u->wasRecentlyCreated || $u->wasChanged('name') || $u->wasChanged('username')) {
                ScanContent::for('profile', $u->id);
            }
        });
        $this->rateLimits();
    }

    /** Limits are keyed on the real client address (see ResolveClientIp) and, when signed in, on the user. */
    private function rateLimits(): void
    {
        $ip = fn (Request $r): string => 'ip:'.$r->ip();
        $who = fn (Request $r): string => (string) ($r->user('sanctum')?->getAuthIdentifier() ?? $r->ip());
        RateLimiter::for('read', fn (Request $r) => Limit::perMinute(120)->by($ip($r)));
        RateLimiter::for('lookup', fn (Request $r) => Limit::perMinute(60)->by($ip($r)));
        RateLimiter::for('suggest', fn (Request $r) => Limit::perMinute(60)->by($ip($r)));
        RateLimiter::for('counter', fn (Request $r) => Limit::perMinute(30)->by($ip($r)));
        RateLimiter::for('device', fn (Request $r) => Limit::perMinute(10)->by($ip($r)));
        RateLimiter::for('device-poll', fn (Request $r) => Limit::perMinute(30)->by($ip($r)));
        RateLimiter::for('write', fn (Request $r) => [
            Limit::perMinute(60)->by('u:'.($who($r))),
            Limit::perHour(600)->by('u:'.($who($r)).':h'),
            Limit::perMinute(120)->by($ip($r)),
        ]);
        RateLimiter::for('sync', fn (Request $r) => [Limit::perMinute(120)->by('u:'.($who($r))), Limit::perMinute(240)->by($ip($r))]);
        RateLimiter::for('library', fn (Request $r) => [Limit::perMinute(240)->by('u:'.($who($r)).':lib'), Limit::perMinute(240)->by($ip($r))]);
        // Messenger sign-in: starting a request or a callback is limited per address; polling is a little more generous.
        RateLimiter::for('messenger-start', fn (Request $r) => Limit::perMinute(12)->by('ms:'.$r->ip()));
        RateLimiter::for('messenger-poll', fn (Request $r) => Limit::perMinute(90)->by('mp:'.$r->ip()));
        RateLimiter::for('messenger-webhook', fn (Request $r) => Limit::perMinute(600)->by('mw:'.$r->ip()));
        RateLimiter::for('username-check', fn (Request $r) => [Limit::perMinute(40)->by('uc:'.($r->user()?->getAuthIdentifier() ?? $r->ip())), Limit::perMinute(120)->by('uc:'.$r->ip())]);
        RateLimiter::for('avatar-upload', fn (Request $r) => [Limit::perHour(20)->by('au:'.($r->user()?->getAuthIdentifier() ?? $r->ip()))]);
        RateLimiter::for('login', fn (Request $r) => [Limit::perMinute(10)->by($ip($r)), Limit::perMinute(5)->by('e:'.strtolower((string) $r->input('email')).$ip($r))]);
    }
}
