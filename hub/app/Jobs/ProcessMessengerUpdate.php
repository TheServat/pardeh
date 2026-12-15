<?php

namespace App\Jobs;

use App\Domain\Messenger\BotApi;
use App\Domain\Messenger\BotHandler;
use App\Domain\Messenger\IdentityResolver;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;

/** Applies one messenger update. Safe to run twice: the handler deduplicates by update_id inside its transaction. */
class ProcessMessengerUpdate implements ShouldQueue
{
    use Queueable;

    public int $tries = 3;

    /** @return list<int> */
    public function backoff(): array
    {
        return [5, 30];
    }

    /** @param array<string, mixed> $update */
    public function __construct(public string $provider, public array $update) {}

    public function handle(IdentityResolver $resolver): void
    {
        (new BotHandler($resolver, new BotApi($this->provider), $this->provider))->handle($this->update);
    }
}
