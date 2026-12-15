<?php

namespace App\Domain\Messenger;

use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\RateLimiter;

/**
 * Handles one Bot API update of the sign-in conversation: /start <nonce>, the shared contact, the Confirm / Cancel buttons.
 *
 * Idempotency and failure model: the update_id row and every state change are written in ONE transaction, so a
 * redelivered update is a no-op and a crash before commit leaves nothing half done. Messages to the user are sent after
 * the commit and are best effort (the user can tap /start again). The bot never trusts anything but the sender id
 * Bale/Telegram attaches to the update.
 */
class BotHandler
{
    private const PER_USER_PER_MINUTE = 20;

    public function __construct(private readonly IdentityResolver $resolver, private readonly BotApi $api, private readonly string $provider = Providers::BALE) {}

    /** @param array<string, mixed> $update */
    public function handle(array $update): void
    {
        $id = $update['update_id'] ?? null;
        if (! is_int($id) && ! (is_string($id) && ctype_digit($id))) {
            return;
        }
        $out = DB::transaction(function () use ($update, $id): array {
            if (DB::table('messenger_updates')->insertOrIgnore(['provider' => $this->provider, 'update_id' => (int) $id, 'created_at' => now()]) === 0) {
                return [];   // duplicate delivery
            }

            return $this->process($update);
        });
        foreach ($out as [$method, $params]) {
            try {
                $this->api->call($method, $params);
            } catch (\Throwable $e) {
                Log::warning('messenger send failed', ['provider' => $this->provider, 'method' => $method, 'error' => $e->getMessage()]);
            }
        }
    }

    /**
     * @param  array<string, mixed>  $u
     * @return list<array{0: string, 1: array<string, mixed>}>
     */
    private function process(array $u): array
    {
        $from = (array) ($u['message']['from'] ?? $u['callback_query']['from'] ?? []);
        $uid = isset($from['id']) && (is_int($from['id']) || ctype_digit((string) $from['id'])) ? (string) $from['id'] : null;
        if ($uid === null || ($from['is_bot'] ?? false) === true) {
            return [];
        }
        $key = 'msgr:'.$this->provider.':'.$uid;   // per messenger user, so one account cannot flood the flow
        if (RateLimiter::tooManyAttempts($key, self::PER_USER_PER_MINUTE)) {
            return [];
        }
        RateLimiter::hit($key, 60);
        $lang = str_starts_with(strtolower((string) ($from['language_code'] ?? 'fa')), 'en') ? 'en' : 'fa';

        if (isset($u['callback_query'])) {
            return $this->callback((array) $u['callback_query'], $uid, $lang);
        }
        $m = (array) ($u['message'] ?? []);
        $chat = (array) ($m['chat'] ?? []);
        // Only a private chat with the bot takes part: groups and channels are ignored.
        if (($chat['type'] ?? 'private') !== 'private' || ! isset($chat['id'])) {
            return [];
        }
        $chatId = (string) $chat['id'];
        if (isset($m['contact'])) {
            return $this->contact((array) $m['contact'], $uid, $chatId, $lang, trim(($from['first_name'] ?? '').' '.($from['last_name'] ?? '')));
        }
        $text = trim((string) ($m['text'] ?? ''));
        if (str_starts_with($text, '/start')) {
            return $this->start(trim(substr($text, 6)), $uid, $chatId, $lang, trim(($from['first_name'] ?? '').' '.($from['last_name'] ?? '')));
        }

        return [['sendMessage', ['chat_id' => $chatId, 'text' => $this->t('help', $lang)]]];
    }

    /** @return list<array{0: string, 1: array<string, mixed>}> */
    private function start(string $nonce, string $uid, string $chatId, string $lang, string $name): array
    {
        if (preg_match('/^[A-Za-z0-9_-]{16,64}$/', $nonce) !== 1) {
            return [$this->say($chatId, 'help', $lang)];
        }
        $row = DB::table('messenger_logins')->where('nonce_hash', LoginRequests::hash($nonce))->where('provider', $this->provider)->first();
        if ($row === null || $row->state !== 'pending' || $row->expires_at < now()->toDateTimeString()) {
            return [$this->say($chatId, 'expired', $lang)];
        }
        $known = DB::table('user_identities')->where('provider', $this->provider)->where('provider_user_id', $uid)->exists();
        $next = $known ? 'awaiting_confirm' : 'awaiting_contact';
        // First messenger user to open the link owns the request; the conditional UPDATE settles a race between two.
        $won = DB::table('messenger_logins')->where('id', $row->id)->where('state', 'pending')
            ->update(['state' => $next, 'provider_user_id' => $uid, 'chat_id' => $chatId, 'locale' => $lang]);
        if ($won !== 1) {
            return [$this->say($chatId, 'expired', $lang)];
        }
        if ($known) {
            return $this->askConfirm($row->id, $row, $uid, null, $chatId, $lang);
        }

        return [['sendMessage', ['chat_id' => $chatId, 'text' => $this->t('ask_contact', $lang), 'reply_markup' => ['keyboard' => [[['text' => $this->t('share_button', $lang), 'request_contact' => true]]], 'resize_keyboard' => true, 'one_time_keyboard' => true]]]];
    }

    /**
     * @param  array<string, mixed>  $contact
     * @return list<array{0: string, 1: array<string, mixed>}>
     */
    private function contact(array $contact, string $uid, string $chatId, string $lang, string $name): array
    {
        $row = DB::table('messenger_logins')->where('provider', $this->provider)->where('provider_user_id', $uid)->where('state', 'awaiting_contact')
            ->where('expires_at', '>', now())->orderByDesc('id')->lockForUpdate()->first();
        if ($row === null) {
            return [$this->say($chatId, 'expired', $lang)];
        }
        // A user can forward or pick somebody else's contact: only the sender's own number counts.
        if (! isset($contact['user_id']) || (string) $contact['user_id'] !== $uid) {
            return [$this->say($chatId, 'contact_mismatch', $lang)];
        }
        $phone = Phone::normalise(isset($contact['phone_number']) ? (string) $contact['phone_number'] : null);
        if ($phone === null) {
            return [$this->say($chatId, 'contact_invalid', $lang)];
        }
        DB::table('messenger_logins')->where('id', $row->id)->update(['state' => 'awaiting_confirm', 'phone' => $phone]);
        $out = [['sendMessage', ['chat_id' => $chatId, 'text' => $this->t('contact_ok', $lang), 'reply_markup' => ['remove_keyboard' => true]]]];

        return array_merge($out, $this->askConfirm($row->id, $row, $uid, $phone, $chatId, $lang));
    }

    /** @return list<array{0: string, 1: array<string, mixed>}> */
    private function askConfirm(int $id, object $row, string $uid, ?string $phone, string $chatId, string $lang): array
    {
        $account = $this->t('account_new', $lang);
        if ($row->mode === 'link') {
            $u = \App\Models\User::query()->find($row->link_user_id);
            $account = $u === null ? $account : IdentityResolver::maskedAccount($u);
        } else {
            $p = $this->resolver->preview($this->provider, $uid, $phone);
            if (isset($p['user'])) {
                $account = IdentityResolver::maskedAccount($p['user']);
            }
        }
        $text = $this->t($row->mode === 'link' ? 'confirm_link' : 'confirm', $lang, ['client' => $row->client_label ?: '-', 'account' => $account]);

        return [['sendMessage', ['chat_id' => $chatId, 'text' => $text, 'reply_markup' => ['inline_keyboard' => [[
            ['text' => $this->t('btn_confirm', $lang), 'callback_data' => 'ok:'.$id],
            ['text' => $this->t('btn_cancel', $lang), 'callback_data' => 'no:'.$id],
        ]]]]]];
    }

    /**
     * @param  array<string, mixed>  $cb
     * @return list<array{0: string, 1: array<string, mixed>}>
     */
    private function callback(array $cb, string $uid, string $lang): array
    {
        $answer = fn (string $key) => ['answerCallbackQuery', ['callback_query_id' => (string) ($cb['id'] ?? ''), 'text' => $this->t($key, $lang)]];
        if (preg_match('/^(ok|no):(\d{1,18})$/', (string) ($cb['data'] ?? ''), $m) !== 1) {
            return [$answer('expired')];
        }
        // The row is locked, so a double tap (or a retry of the same press) is decided once.
        $row = DB::table('messenger_logins')->where('id', (int) $m[2])->where('provider', $this->provider)->lockForUpdate()->first();
        if ($row === null || $row->provider_user_id !== $uid || $row->state !== 'awaiting_confirm' || $row->expires_at < now()->toDateTimeString()) {
            return [$answer('expired')];
        }
        $chat = (string) ($cb['message']['chat']['id'] ?? $row->chat_id);
        $msgId = $cb['message']['message_id'] ?? null;
        $edit = fn (string $key) => $msgId === null ? ['sendMessage', ['chat_id' => $chat, 'text' => $this->t($key, $lang)]] : ['editMessageText', ['chat_id' => $chat, 'message_id' => $msgId, 'text' => $this->t($key, $lang)]];
        if ($m[1] === 'no') {
            DB::table('messenger_logins')->where('id', $row->id)->update(['state' => 'cancelled', 'phone' => null]);

            return [$answer('cancelled'), $edit('cancelled')];
        }
        $name = trim((string) (($cb['from']['first_name'] ?? '').' '.($cb['from']['last_name'] ?? '')));
        if ($row->mode === 'link') {
            $r = $this->resolver->link(\App\Models\User::query()->findOrFail($row->link_user_id), $this->provider, $uid, $row->phone);
        } else {
            $r = $this->resolver->resolve($this->provider, $uid, $row->phone, $name, $row->locale);
        }
        if (isset($r['error'])) {
            DB::table('messenger_logins')->where('id', $row->id)->update(['state' => 'failed', 'error' => $r['error'], 'phone' => null]);

            return [$answer('err_'.$r['error']), $edit('err_'.$r['error'])];
        }
        DB::table('messenger_logins')->where('id', $row->id)->update(['state' => 'confirmed', 'user_id' => $r['user']->id, 'phone' => null]);

        return [$answer('done'), $edit('done')];
    }

    /** @return array{0: string, 1: array<string, mixed>} */
    private function say(string $chatId, string $key, string $lang): array
    {
        return ['sendMessage', ['chat_id' => $chatId, 'text' => $this->t($key, $lang)]];
    }

    /** @param array<string, string> $vars */
    private function t(string $key, string $lang, array $vars = []): string
    {
        return __('messenger.'.$key, $vars, $lang);
    }
}
