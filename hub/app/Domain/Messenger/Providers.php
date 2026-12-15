<?php

namespace App\Domain\Messenger;

/** Which messengers are configured. A messenger whose env values are not set is hidden everywhere. */
final class Providers
{
    public const TELEGRAM = 'telegram';

    public const BALE = 'bale';

    public const ALL = [self::TELEGRAM, self::BALE];

    public static function enabled(string $provider): bool
    {
        return match ($provider) {
            self::TELEGRAM => filled(config('services.telegram.client_id')) && filled(config('services.telegram.client_secret')),
            self::BALE => filled(config('services.bale.token')) && filled(config('services.bale.username')),
            default => false,
        };
    }

    /** @return list<string> */
    public static function active(): array
    {
        return array_values(array_filter(self::ALL, self::enabled(...)));
    }

    public static function label(string $provider): string
    {
        return __('hub.messenger.'.$provider);
    }

    /**
     * The secret in the Bale webhook path. BALE_WEBHOOK_SECRET may set it (32 to 128 URL-safe characters); otherwise it is
     * derived from APP_KEY and the bot token, so nothing extra has to be configured and it changes with either of them.
     */
    public static function baleWebhookSecret(): string
    {
        $set = (string) config('services.bale.webhook_secret');
        if (preg_match('/^[A-Za-z0-9_-]{32,128}$/', $set) === 1) {
            return $set;
        }

        return hash_hmac('sha256', 'bale-webhook:'.config('services.bale.token'), (string) config('app.key'));
    }

    public static function baleLink(string $nonce): string
    {
        return rtrim((string) config('services.bale.link'), '/').'/'.rawurlencode((string) config('services.bale.username')).'?start='.$nonce;
    }
}
