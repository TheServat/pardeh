<?php

namespace App\Domain\Messenger;

use App\Models\User;
use Illuminate\Support\Facades\DB;

/**
 * One-time sign-in requests of the bot flow. The nonce (192 random bits) is shown to the browser once and stored only as
 * a SHA-256 hash; it expires after 5 minutes and is single use. Every request is bound to the browser session that
 * created it (`browser_hash`), so a deep link forwarded to somebody else can never sign a different browser in.
 */
class LoginRequests
{
    public const TTL_SECONDS = 300;

    /** @return array{nonce: string, expires_at: \Illuminate\Support\Carbon} */
    public function create(string $provider, string $browserToken, string $mode, ?User $linkUser, string $locale, string $clientLabel): array
    {
        $nonce = rtrim(strtr(base64_encode(random_bytes(24)), '+/', '-_'), '=');
        $expires = now()->addSeconds(self::TTL_SECONDS);
        DB::table('messenger_logins')->insert([
            'nonce_hash' => self::hash($nonce), 'browser_hash' => self::hash($browserToken), 'provider' => $provider, 'mode' => $mode,
            'link_user_id' => $linkUser?->id, 'locale' => $locale, 'client_label' => mb_substr($clientLabel, 0, 120), 'expires_at' => $expires,
        ]);

        return ['nonce' => $nonce, 'expires_at' => $expires];
    }

    /** The request of this browser, or null (unknown nonce, other browser, expired and swept). */
    public function forBrowser(string $nonce, string $browserToken): ?object
    {
        $row = DB::table('messenger_logins')->where('nonce_hash', self::hash($nonce))->first();

        return $row !== null && hash_equals($row->browser_hash, self::hash($browserToken)) ? $row : null;
    }

    /** What the polling page shows: pending | confirmed | failed(error) | cancelled | expired. */
    public function status(object $row): array
    {
        if ($row->state === 'consumed' || $row->expires_at < now()->toDateTimeString() && $row->state !== 'confirmed') {
            return ['status' => 'expired'];
        }

        return match ($row->state) {
            'confirmed' => ['status' => 'confirmed'],
            'failed' => ['status' => 'failed', 'error' => $row->error],
            'cancelled' => ['status' => 'cancelled'],
            default => ['status' => 'pending', 'step' => $row->state],
        };
    }

    /**
     * Takes the confirmed request for the browser, exactly once: the conditional UPDATE is the single-use gate, so two
     * concurrent completions (double submit, two tabs) cannot both win. Returns the account id or null.
     */
    public function consume(string $nonce, string $browserToken): ?object
    {
        $row = $this->forBrowser($nonce, $browserToken);
        if ($row === null || $row->state !== 'confirmed' || $row->user_id === null) {
            return null;
        }
        $won = DB::table('messenger_logins')->where('id', $row->id)->where('state', 'confirmed')->where('expires_at', '>', now()->subMinutes(10))->update(['state' => 'consumed']);

        return $won === 1 ? $row : null;
    }

    public function cancel(string $nonce, string $browserToken): void
    {
        $row = $this->forBrowser($nonce, $browserToken);
        if ($row !== null) {
            DB::table('messenger_logins')->where('id', $row->id)->whereIn('state', ['pending', 'awaiting_contact', 'awaiting_confirm'])->update(['state' => 'cancelled', 'phone' => null]);
        }
    }

    /** Hourly sweep: nothing about a request (phone included) outlives its use for long. */
    public static function prune(): void
    {
        DB::table('messenger_logins')->where('expires_at', '<', now()->subHour())->delete();
        DB::table('messenger_updates')->where('created_at', '<', now()->subDays(3))->delete();
    }

    public static function hash(string $v): string
    {
        return hash('sha256', $v);
    }
}
