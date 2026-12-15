<?php

namespace App\Domain\Captcha;

/** Port to the puzzle captcha. The Hub only asks "is this token valid for this action"; Kelid implements it. */
interface CaptchaVerifier
{
    /** True only for a fresh, unused token issued for this action. Must never throw: unavailable means false (fail closed). */
    public function verify(string $token, string $action, ?string $ip): bool;

    /** @return array<string, mixed>|null A new challenge for the web element, or null when the captcha cannot be served. */
    public function challenge(string $action, string $difficulty): ?array;

    public function available(): bool;
}
