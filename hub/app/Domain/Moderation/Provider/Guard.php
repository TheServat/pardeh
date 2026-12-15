<?php

namespace App\Domain\Moderation\Provider;

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\PendingRequest;
use Illuminate\Http\Client\RequestException;
use Illuminate\Http\Client\Response;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Throwable;

/**
 * Every external call goes through here: a daily call budget (atomic), a circuit breaker, a hard timeout and bounded
 * retries with exponential backoff and jitter. Failures surface as ProviderUnavailable so scanning degrades gracefully.
 */
final class Guard
{
    public static function call(string $provider, callable $send): Response
    {
        $cfg = config('moderation.http');
        $breaker = 'moderation:breaker:'.$provider;
        if ((int) Cache::get($breaker.':open_until', 0) > time()) {
            throw new ProviderUnavailable("$provider circuit open");
        }
        if (! self::reserve($provider, (int) $cfg['daily_budget'])) {
            throw new ProviderUnavailable("$provider daily budget spent");
        }
        try {
            $base = Http::timeout((int) $cfg['timeout'])->connectTimeout(min(5, (int) $cfg['timeout']))->acceptJson()
                ->retry((int) $cfg['retries'] + 1, fn (int $attempt) => (int) ($cfg['retry_base_ms'] * 2 ** ($attempt - 1) + random_int(0, max(1, (int) $cfg['retry_base_ms']))),
                    fn (Throwable $e) => $e instanceof ConnectionException || ($e instanceof RequestException && ($e->response->status() === 429 || $e->response->serverError())), false);
            /** @var Response $response */
            $response = $send($base);
            if ($response->failed()) {
                throw new ProviderUnavailable("$provider answered ".$response->status());
            }
            Cache::forget($breaker.':fails');

            return $response;
        } catch (ProviderUnavailable $e) {
            self::fail($breaker, (int) $cfg['breaker_failures'], (int) $cfg['breaker_seconds']);
            throw $e;
        } catch (Throwable $e) {
            self::fail($breaker, (int) $cfg['breaker_failures'], (int) $cfg['breaker_seconds']);
            throw new ProviderUnavailable("$provider failed: ".$e::class, 0, $e);
        }
    }

    /** Takes one call from today's budget. One conditional UPDATE, so concurrent workers never overspend. */
    private static function reserve(string $provider, int $budget): bool
    {
        $day = now()->toDateString();
        DB::table('moderation_usage')->insertOrIgnore(['day' => $day, 'provider' => $provider, 'calls' => 0]);
        $q = DB::table('moderation_usage')->where(['day' => $day, 'provider' => $provider]);
        if ($budget > 0) {
            $q->where('calls', '<', $budget);
        }

        return $q->update(['calls' => DB::raw('calls + 1')]) === 1;
    }

    private static function fail(string $breaker, int $limit, int $seconds): void
    {
        Cache::add($breaker.':fails', 0, $seconds * 4);
        if ((int) Cache::increment($breaker.':fails') >= $limit) {
            Cache::put($breaker.':open_until', time() + $seconds, $seconds);
            Cache::forget($breaker.':fails');
        }
    }

    /** True while the circuit for a provider is open (shown in the admin). */
    public static function isOpen(string $provider): bool
    {
        return (int) Cache::get('moderation:breaker:'.$provider.':open_until', 0) > time();
    }

    public static function usedToday(string $provider): int
    {
        return (int) DB::table('moderation_usage')->where(['day' => now()->toDateString(), 'provider' => $provider])->value('calls');
    }
}
