<?php

namespace App\Domain\Site;

use App\Models\User;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Admin-editable site settings with defaults. Public pages are cached against a content version that every publish
 * or settings change bumps, so edits go live precisely and the rest of the time pages stay cached.
 */
final class Settings
{
    /** @return array<string, mixed> */
    public static function defaults(): array
    {
        return [
            'site.name' => 'Pisheyar',
            'site.name_fa' => "پیشه\u{200C}یار",          // brand in Persian page titles
            'site.repo_url' => config('hub.repo_url'),
            'site.contact_email' => config('hub.contact_email'),
            'site.social' => [],                       // list of {label, url}
            'site.org_name' => 'Pisheyar',
            'site.play_url' => '',                     // Google Play listing, shown next to the APK button once set (https://play.google.com/…)
            'signup.enabled' => true,
            'google.enabled' => true,
            'captcha.level' => 'normal',               // easy | normal | hard
            'captcha.signup' => false,
            'captcha.login' => false,                  // risk based: only after failures
            'captcha.reset' => false,
            'captcha.verify_resend' => false,
            'captcha.device' => false,
            'captcha.report' => false,
            'captcha.contact' => false,
            'captcha.costly' => false,
            'releases.mirror' => false,
            'releases.platforms' => ['windows' => true, 'macos' => true, 'linux' => true, 'android' => true],
            'robots.extra' => '',
            'llms.text' => '',
            'leaderboard.enabled' => true,
        ];
    }

    /** @return array<string, mixed> */
    public static function all(): array
    {
        return Cache::remember('site:settings:'.self::version(), 3600, function (): array {
            $stored = DB::table('site_settings')->pluck('value', 'key')->map(fn ($v) => json_decode((string) $v, true))->all();

            return array_replace(self::defaults(), $stored);
        });
    }

    public static function get(string $key, mixed $default = null): mixed
    {
        return self::all()[$key] ?? $default;
    }

    public static function set(string $key, mixed $value, ?User $by = null): void
    {
        $before = self::get($key);
        if ($before === $value) {
            return;
        }
        DB::table('site_settings')->upsert([['key' => $key, 'value' => json_encode($value, JSON_UNESCAPED_UNICODE), 'updated_by' => $by?->id, 'updated_at' => now()]], ['key'], ['value', 'updated_by', 'updated_at']);
        Audit::log($by, 'setting.update', 'setting', $key, ['value' => $before], ['value' => $value]);
        self::bump();
    }

    public static function version(): int
    {
        return (int) Cache::get('site:version', 1);
    }

    /** Invalidates every cached public page and the settings snapshot. */
    public static function bump(): void
    {
        Cache::add('site:version', 1);
        Cache::increment('site:version');   // atomic, so two concurrent publishes never reuse a version
    }
}
