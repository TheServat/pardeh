<?php

namespace App\Domain\Messenger;

use Firebase\JWT\JWK;
use Firebase\JWT\JWT;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use RuntimeException;
use Throwable;

/**
 * Telegram sign-in over OpenID Connect: Authorization Code with PKCE (S256). The id_token is verified here (signature
 * against Telegram's JWKS with RS256 only, issuer, audience, expiry, nonce); Telegram has no userinfo endpoint.
 */
class TelegramOidc
{
    public const REDIRECT_PATH = '/auth/telegram/callback';

    public static function redirectUri(): string
    {
        return rtrim((string) config('app.url'), '/').self::REDIRECT_PATH;
    }

    /** @return array{state: string, verifier: string, nonce: string} secrets to keep in the browser session */
    public function newSecrets(): array
    {
        $rand = fn (int $n) => rtrim(strtr(base64_encode(random_bytes($n)), '+/', '-_'), '=');

        return ['state' => $rand(24), 'verifier' => $rand(48), 'nonce' => $rand(24)];
    }

    /** @param array{state: string, verifier: string, nonce: string} $s */
    public function authorizeUrl(array $s): string
    {
        $challenge = rtrim(strtr(base64_encode(hash('sha256', $s['verifier'], true)), '+/', '-_'), '=');

        return config('services.telegram.authorize_url').'?'.http_build_query([
            'client_id' => config('services.telegram.client_id'), 'redirect_uri' => self::redirectUri(), 'response_type' => 'code',
            'scope' => 'openid profile phone', 'state' => $s['state'], 'code_challenge' => $challenge, 'code_challenge_method' => 'S256', 'nonce' => $s['nonce'],
        ], '', '&', PHP_QUERY_RFC3986);
    }

    /**
     * Exchanges the code and returns the verified claims.
     *
     * @return array<string, mixed>
     *
     * @throws RuntimeException when Telegram is unreachable or the token does not verify
     */
    public function claims(string $code, string $verifier, string $nonce): array
    {
        $cfg = (array) config('services.telegram');
        try {
            $r = Http::asForm()->withBasicAuth((string) $cfg['client_id'], (string) $cfg['client_secret'])->acceptJson()->connectTimeout(4)->timeout(10)
                ->retry([300, 900], when: fn ($e) => $e instanceof ConnectionException, throw: false)
                ->post((string) $cfg['token_url'], ['grant_type' => 'authorization_code', 'code' => $code, 'redirect_uri' => self::redirectUri(), 'client_id' => $cfg['client_id'], 'code_verifier' => $verifier]);
        } catch (ConnectionException) {
            throw new RuntimeException('telegram token endpoint unreachable');
        }
        $idToken = $r->json('id_token');
        if (! $r->successful() || ! is_string($idToken) || $idToken === '') {
            throw new RuntimeException('telegram token exchange failed: HTTP '.$r->status());
        }
        try {
            $claims = (array) $this->decode($idToken);
        } catch (Throwable $e) {
            throw new RuntimeException('telegram id_token rejected: '.$e::class);
        }
        $aud = $claims['aud'] ?? null;
        $audOk = is_array($aud) ? in_array((string) $cfg['client_id'], array_map('strval', $aud), true) : hash_equals((string) $cfg['client_id'], (string) $aud);
        if (($claims['iss'] ?? null) !== $cfg['issuer'] || ! $audOk || ! hash_equals($nonce, (string) ($claims['nonce'] ?? '')) || (string) ($claims['sub'] ?? '') === '') {
            throw new RuntimeException('telegram id_token claims rejected');
        }

        return $claims;
    }

    /** Signature and expiry (60 s clock leeway). A key id unknown to the cached key set refreshes it once. */
    private function decode(string $jwt): object
    {
        JWT::$leeway = 60;
        foreach ([false, true] as $refresh) {
            try {
                return JWT::decode($jwt, JWK::parseKeySet($this->jwks($refresh), 'RS256'));
            } catch (\UnexpectedValueException $e) {
                if ($refresh || ! str_contains($e->getMessage(), '"kid"')) {
                    throw $e;
                }
            }
        }
        throw new RuntimeException('unreachable');
    }

    /** @return array<string, mixed> */
    private function jwks(bool $refresh): array
    {
        if ($refresh) {
            Cache::forget('telegram.jwks');
        }

        return Cache::remember('telegram.jwks', 3600, function (): array {
            $r = Http::acceptJson()->connectTimeout(4)->timeout(8)->retry([300, 900], throw: false)->get((string) config('services.telegram.jwks_url'));
            if (! $r->successful() || ! is_array($r->json('keys'))) {
                throw new RuntimeException('telegram jwks unavailable');
            }

            return $r->json();
        });
    }
}
