<?php

namespace App\Console\Commands;

use App\Domain\Messenger\BotApi;
use App\Domain\Messenger\Providers;
use Illuminate\Console\Command;

class MessengerWebhook extends Command
{
    protected $signature = 'messenger:webhook {action : set, delete or info}';

    protected $description = 'Sets, removes or shows the Bale bot webhook (https://<host>/api/v1/webhooks/bale/<secret>)';

    public function handle(): int
    {
        if (! Providers::enabled(Providers::BALE)) {
            $this->error('Bale is not configured: set BALE_BOT_TOKEN, BALE_BOT_USERNAME.');

            return self::FAILURE;
        }
        $api = new BotApi(Providers::BALE);
        try {
            switch ($this->argument('action')) {
                case 'set':
                    $url = rtrim((string) config('app.url'), '/').'/api/v1/webhooks/bale/'.Providers::baleWebhookSecret();
                    $api->call('setWebhook', ['url' => $url]);
                    $this->info('Webhook set to '.rtrim((string) config('app.url'), '/').'/api/v1/webhooks/bale/<secret>');
                    break;
                case 'delete':
                    $api->call('setWebhook', ['url' => '']);   // Bale: an empty url disables the webhook
                    $this->info('Webhook removed.');
                    break;
                case 'info':
                    $this->line($this->redact((string) json_encode($api->call('getWebhookInfo'), JSON_UNESCAPED_SLASHES)));
                    break;
                default:
                    $this->error('Use set, delete or info.');

                    return self::INVALID;
            }
        } catch (\Throwable $e) {
            $this->error($e->getMessage());

            return self::FAILURE;
        }

        return self::SUCCESS;
    }

    /** The secret is part of the webhook URL: never print it. */
    private function redact(string $s): string
    {
        return str_replace((string) Providers::baleWebhookSecret(), '<secret>', $s);
    }
}
