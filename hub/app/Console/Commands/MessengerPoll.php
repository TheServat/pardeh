<?php

namespace App\Console\Commands;

use App\Domain\Messenger\BotApi;
use App\Domain\Messenger\BotHandler;
use App\Domain\Messenger\IdentityResolver;
use App\Domain\Messenger\Providers;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;

/**
 * Long polling (getUpdates) fallback for when the webhook cannot be used. Remove the webhook first
 * (`messenger:webhook delete`). Updates are handled in this process; a restart may redeliver the last ones, which the
 * update_id deduplication makes harmless.
 */
class MessengerPoll extends Command
{
    protected $signature = 'messenger:poll {--once : fetch one batch and stop} {--timeout=25 : long-poll seconds}';

    protected $description = 'Runs the Bale bot with getUpdates long polling (fallback to the webhook)';

    private bool $stop = false;

    public function handle(IdentityResolver $resolver): int
    {
        if (! Providers::enabled(Providers::BALE)) {
            $this->error('Bale is not configured.');

            return self::FAILURE;
        }
        if (function_exists('pcntl_async_signals')) {
            pcntl_async_signals(true);
            pcntl_signal(SIGTERM, fn () => $this->stop = true);
            pcntl_signal(SIGINT, fn () => $this->stop = true);
        }
        $api = new BotApi(Providers::BALE);
        $handler = new BotHandler($resolver, $api, Providers::BALE);
        $offset = null;
        $failures = 0;
        while (! $this->stop) {
            try {
                $timeout = (int) $this->option('timeout');
                $updates = $api->call('getUpdates', array_filter(['offset' => $offset, 'timeout' => $timeout, 'limit' => 50], fn ($v) => $v !== null), $timeout + 10);
                $failures = 0;
                foreach ($updates as $u) {
                    if (! is_array($u) || ! isset($u['update_id'])) {
                        continue;
                    }
                    try {
                        $handler->handle($u);
                    } catch (\Throwable $e) {
                        Log::error('messenger update failed', ['update_id' => $u['update_id'], 'error' => $e->getMessage()]);
                    }
                    $offset = max((int) $offset, (int) $u['update_id'] + 1);   // advance even on failure: a poison update must not block the queue
                }
            } catch (\Throwable $e) {
                $failures++;
                $this->warn($e->getMessage());
                sleep(min(60, 2 ** min($failures, 6)));   // backoff when Bale is unreachable
            }
            if ($this->option('once')) {
                break;
            }
        }

        return self::SUCCESS;
    }
}
