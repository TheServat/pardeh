<?php

namespace App\Domain\Captcha;

/** Test double: the token "valid" passes once, everything else fails. */
final class FakeCaptcha implements CaptchaVerifier
{
    /** @var array<string, true> */
    private array $used = [];

    public function __construct(private readonly bool $up = true) {}

    public function available(): bool
    {
        return $this->up;
    }

    public function verify(string $token, string $action, ?string $ip): bool
    {
        if (! $this->up || $token !== 'valid' || isset($this->used[$token.$action])) {
            return false;
        }
        $this->used[$token.$action] = true;

        return true;
    }

    public function challenge(string $action, string $difficulty): ?array
    {
        return $this->up ? ['id' => 'fake', 'action' => $action, 'difficulty' => $difficulty] : null;
    }
}
