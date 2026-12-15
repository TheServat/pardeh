<?php

namespace App\Domain\Captcha;

use Throwable;

/**
 * Adapter over the native PHP package tejaratshayan/kelid. Until the package is installed (or if it fails at run
 * time) every call answers "not available / not verified", so protected forms stay closed instead of open.
 */
final class KelidCaptcha implements CaptchaVerifier
{
    private const GATE = 'TejaratShayan\\Kelid\\Gate\\Gate';

    public function available(): bool
    {
        return class_exists(self::GATE);
    }

    public function verify(string $token, string $action, ?string $ip): bool
    {
        if (! $this->available() || $token === '') {
            return false;
        }
        try {
            return (bool) app(self::GATE)->verify($token, ['action' => $action, 'ip' => $ip]);
        } catch (Throwable $e) {
            report($e);

            return false;
        }
    }

    public function challenge(string $action, string $difficulty): ?array
    {
        if (! $this->available()) {
            return null;
        }
        try {
            return (array) app(self::GATE)->challenge(['action' => $action, 'difficulty' => $difficulty]);
        } catch (Throwable $e) {
            report($e);

            return null;
        }
    }
}
