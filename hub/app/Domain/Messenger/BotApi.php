<?php

namespace App\Domain\Messenger;

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\RequestException;
use Illuminate\Support\Facades\Http;
use RuntimeException;

/**
 * Minimal Bot API client (Bale's API mirrors Telegram's). Every call has a connect and total timeout and a bounded
 * retry with backoff on network errors, 429 and 5xx. The token is part of the URL, so exceptions are rebuilt
 * without it: neither logs nor error pages ever contain the token.
 */
class BotApi
{
    public function __construct(private readonly string $provider) {}

    /**
     * @param  array<string, mixed>  $params
     * @return array<string, mixed>
     */
    public function call(string $method, array $params = [], int $timeout = 8): array
    {
        $cfg = (array) config('services.'.$this->provider);
        $url = rtrim((string) $cfg['api'], '/').'/bot'.$cfg['token'].'/'.$method;
        try {
            $r = Http::acceptJson()->connectTimeout(4)->timeout($timeout)
                ->retry([300, 900], when: fn ($e) => $e instanceof ConnectionException || ($e instanceof RequestException && ($e->response->status() === 429 || $e->response->serverError())), throw: false)
                ->post($url, $params);
        } catch (ConnectionException) {
            throw new RuntimeException($this->provider.' '.$method.': connection failed');
        }
        $body = $r->json();
        if (! $r->successful() || ! is_array($body) || ($body['ok'] ?? false) !== true) {
            throw new RuntimeException($this->provider.' '.$method.': HTTP '.$r->status());
        }

        return is_array($body['result'] ?? null) ? $body['result'] : ['value' => $body['result'] ?? null];
    }
}
