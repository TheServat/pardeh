<?php

namespace Tests\Feature;

use App\Domain\Messenger\BotApi;
use App\Domain\Messenger\LoginRequests;
use App\Domain\Site\Settings;
use App\Models\User;
use Firebase\JWT\JWT;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\Request as HttpRequest;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

/** Telegram (OpenID Connect) and Bale (bot flow) sign-in, linking, phone de-duplication and the security cases around them. */
class MessengerSignInTest extends TestCase
{
    use RefreshDatabase;

    private const SECRET = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';

    private int $updateId = 1000;

    private string $privateKey = '';

    private string $tgToken = '';

    /** @var array<string, mixed> */
    private array $jwks = [];

    protected function setUp(): void
    {
        parent::setUp();
        config([
            'services.bale.token' => '111:secret-token', 'services.bale.username' => 'oly_bot', 'services.bale.webhook_secret' => self::SECRET,
            'services.telegram.client_id' => '7654321', 'services.telegram.client_secret' => 'tg-secret', 'app.url' => 'https://oly.test',
        ]);
        Settings::set('signup.enabled', true);
        Http::fake([
            'oauth.telegram.org/token' => fn () => Http::response(['access_token' => 'a', 'token_type' => 'Bearer', 'expires_in' => 3600, 'id_token' => $this->tgToken]),
            'oauth.telegram.org/.well-known/jwks.json' => fn () => Http::response($this->jwks),
        ]);
        $key = openssl_pkey_new(['private_key_bits' => 2048, 'private_key_type' => OPENSSL_KEYTYPE_RSA]);
        openssl_pkey_export($key, $this->privateKey);
        $d = openssl_pkey_get_details($key);
        $b64 = fn (string $b) => rtrim(strtr(base64_encode($b), '+/', '-_'), '=');
        $this->jwks = ['keys' => [['kty' => 'RSA', 'kid' => 'k1', 'use' => 'sig', 'alg' => 'RS256', 'n' => $b64($d['rsa']['n']), 'e' => $b64($d['rsa']['e'])]]];
    }

    // ---- helpers: Bale ----

    private function fakeBale(): void
    {
        Http::fake(['tapi.bale.ai/*' => Http::response(['ok' => true, 'result' => true])]);
    }

    /** Starts a Bale request in "this browser" and returns the nonce. */
    private function startBale(): string
    {
        $this->post('/auth/bale/start')->assertRedirect('/auth/bale');
        $nonce = (string) session('bale.nonce');
        $this->assertGreaterThanOrEqual(32, strlen($nonce));

        return $nonce;
    }

    /** @param array<string, mixed> $body */
    private function update(array $body, string $secret = self::SECRET, ?int $id = null)
    {
        return $this->postJson('/api/v1/webhooks/bale/'.$secret, ['update_id' => $id ?? ++$this->updateId] + $body);
    }

    /** @return array<string, mixed> */
    private function sender(int $id = 555, string $lang = 'fa'): array
    {
        return ['id' => $id, 'is_bot' => false, 'first_name' => 'Sara', 'language_code' => $lang];
    }

    private function sendStart(string $nonce, int $uid = 555)
    {
        return $this->update(['message' => ['message_id' => 1, 'from' => $this->sender($uid), 'chat' => ['id' => $uid, 'type' => 'private'], 'text' => '/start '.$nonce]]);
    }

    private function sendContact(string $phone, int $uid = 555, ?int $contactUid = null)
    {
        return $this->update(['message' => ['message_id' => 2, 'from' => $this->sender($uid), 'chat' => ['id' => $uid, 'type' => 'private'],
            'contact' => ['phone_number' => $phone, 'first_name' => 'Sara', 'user_id' => $contactUid ?? $uid]]]);
    }

    private function press(string $data, int $uid = 555)
    {
        return $this->update(['callback_query' => ['id' => 'cb1', 'from' => $this->sender($uid), 'data' => $data, 'message' => ['message_id' => 9, 'chat' => ['id' => $uid, 'type' => 'private']]]]);
    }

    private function pendingId(): int
    {
        return (int) DB::table('messenger_logins')->orderByDesc('id')->value('id');
    }

    /** Runs the whole bot conversation up to and including the Confirm tap. */
    private function baleConversation(string $nonce, string $phone = '989121234567', int $uid = 555): void
    {
        $this->sendStart($nonce, $uid)->assertOk();
        $this->sendContact($phone, $uid)->assertOk();
        $this->press('ok:'.$this->pendingId(), $uid)->assertOk();
    }

    /** @return list<array{string, array<string, mixed>}> method name and payload of every bot API call so far */
    private function botCalls(): array
    {
        return Http::recorded()->map(fn (array $pair) => [basename($pair[0]->url()), $pair[0]->data()])->values()->all();
    }

    // ---- Bale: flow ----

    public function test_bale_signs_up_a_new_account_without_email(): void
    {
        $this->fakeBale();
        $this->get('/auth/bale')->assertRedirect('/login');           // nothing started yet
        $nonce = $this->startBale();
        $this->get('/auth/bale')->assertOk()->assertSee('https://ble.ir/oly_bot?start='.$nonce, false);
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'pending');

        $this->sendStart($nonce)->assertOk();
        $this->assertSame('awaiting_contact', DB::table('messenger_logins')->value('state'));
        $this->sendContact('09121234567')->assertOk();
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'pending');
        $this->press('ok:'.$this->pendingId())->assertOk();
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'confirmed');
        $this->assertGuest();                                            // the bot alone never signs the browser in

        $this->post('/auth/bale/complete')->assertRedirect('/account');
        $this->assertAuthenticated();
        $u = User::query()->firstOrFail();
        $this->assertNull($u->email);
        $this->assertSame('+989121234567', $u->phone);
        $this->assertNotNull($u->phone_verified_at);
        $this->assertSame(1, DB::table('user_identities')->where(['user_id' => $u->id, 'provider' => 'bale', 'provider_user_id' => '555'])->count());
        $this->assertDatabaseHas('audit_log', ['action' => 'user.created_via_messenger', 'subject_id' => (string) $u->id]);
        $this->assertNull(DB::table('messenger_logins')->value('phone'), 'the phone is wiped from the request once decided');
        $this->assertStringNotContainsString('9121234567', (string) DB::table('audit_log')->value('after'), 'audit holds only a masked phone');
    }

    public function test_bot_messages_follow_the_users_language_and_never_leak_the_token(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $this->update(['message' => ['from' => $this->sender(555, 'en'), 'chat' => ['id' => 555, 'type' => 'private'], 'text' => '/start '.$nonce]])->assertOk();
        $calls = $this->botCalls();
        $this->assertStringContainsString('share your phone number', $calls[0][1]['text']);
        $this->assertTrue($calls[0][1]['reply_markup']['keyboard'][0][0]['request_contact']);
        $this->assertStringNotContainsString('secret-token', (string) json_encode($calls));
    }

    public function test_a_forwarded_contact_of_another_person_is_rejected(): void
    {
        $this->fakeBale();
        $this->sendStart($this->startBale());
        $this->sendContact('989129999999', 555, 777)->assertOk();     // contact.user_id is somebody else
        $this->assertSame('awaiting_contact', DB::table('messenger_logins')->value('state'));
        $this->assertNull(DB::table('messenger_logins')->value('phone'));
        $this->update(['message' => ['from' => $this->sender(), 'chat' => ['id' => 555, 'type' => 'private'], 'contact' => ['phone_number' => '989129999999']]])->assertOk();   // no user_id at all
        $this->assertSame('awaiting_contact', DB::table('messenger_logins')->value('state'));
        $this->assertSame(0, User::query()->count());
    }

    public function test_unreadable_phone_is_not_accepted(): void
    {
        $this->fakeBale();
        $this->sendStart($this->startBale());
        $this->sendContact('hello')->assertOk();
        $this->assertSame('awaiting_contact', DB::table('messenger_logins')->value('state'));
    }

    public function test_the_request_is_bound_to_the_browser_that_created_it(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $this->baleConversation($nonce);
        // Another browser (empty session, or a forged session value) cannot complete or even see the request.
        $this->flushSession();
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'expired');
        $this->post('/auth/bale/complete')->assertRedirect('/login');
        $this->assertGuest();
        $this->withSession(['bale' => ['nonce' => $nonce], 'msgr_browser' => 'attacker-browser']);
        $this->post('/auth/bale/complete')->assertRedirect('/login');
        $this->assertGuest();
        $this->assertSame('confirmed', DB::table('messenger_logins')->value('state'), 'still waiting for its own browser');
    }

    public function test_a_confirmed_request_is_single_use(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $this->baleConversation($nonce);
        $session = session()->all();
        $this->post('/auth/bale/complete')->assertRedirect('/account');
        $this->post('/logout');
        $this->flushSession();
        $this->withSession($session);                                    // a replay with the very same session values
        $this->post('/auth/bale/complete')->assertRedirect('/login');
        $this->assertGuest();
        $this->assertSame(1, User::query()->count());
    }

    public function test_nonce_is_stored_hashed(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $row = DB::table('messenger_logins')->first();
        $this->assertSame(hash('sha256', $nonce), $row->nonce_hash);
        $this->assertNotSame($nonce, $row->nonce_hash);
        $this->assertSame(hash('sha256', (string) session('msgr_browser')), $row->browser_hash);
    }

    public function test_expired_and_used_nonces_are_refused_in_the_bot(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $this->travel(6)->minutes();
        $this->sendStart($nonce)->assertOk();
        $this->assertSame('pending', DB::table('messenger_logins')->value('state'));
        $this->assertStringContainsString('منقضی', $this->botCalls()[0][1]['text']);
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'expired');
        $this->travelBack();

        $fresh = $this->startBale();                                      // only the first Bale user to open a request owns it
        $this->sendStart($fresh, 555)->assertOk();
        $this->sendStart($fresh, 666)->assertOk();
        $this->assertSame('555', DB::table('messenger_logins')->where('nonce_hash', hash('sha256', $fresh))->value('provider_user_id'));
        $this->sendStart('x', 555)->assertOk();                           // a garbage payload is just a help text
    }

    public function test_confirm_only_works_for_the_messenger_user_who_opened_the_request(): void
    {
        $this->fakeBale();
        $this->sendStart($this->startBale());
        $this->sendContact('09121234567');
        $this->press('ok:'.$this->pendingId(), 777)->assertOk();          // another Bale user taps the button
        $this->assertSame('awaiting_confirm', DB::table('messenger_logins')->value('state'));
        $this->press('no:'.$this->pendingId())->assertOk();
        $this->assertSame('cancelled', DB::table('messenger_logins')->value('state'));
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'cancelled');
        $this->press('ok:'.$this->pendingId())->assertOk();               // too late
        $this->assertSame(0, User::query()->count());
    }

    public function test_double_tap_on_confirm_decides_once(): void
    {
        $this->fakeBale();
        $this->sendStart($this->startBale());
        $this->sendContact('09121234567');
        $id = $this->pendingId();
        $this->press('ok:'.$id);
        $this->press('ok:'.$id);
        $this->assertSame(1, User::query()->count());
        $this->assertSame(1, DB::table('user_identities')->count());
    }

    public function test_cancel_in_the_browser_kills_the_request(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $this->post('/auth/bale/cancel')->assertRedirect('/login');
        $this->sendStart($nonce);
        $this->assertSame('cancelled', DB::table('messenger_logins')->value('state'));
    }

    // ---- Bale: webhook ----

    public function test_webhook_secret_is_checked(): void
    {
        $this->fakeBale();
        $this->update(['message' => []], 'wrong'.str_repeat('a', 35))->assertNotFound();
        $this->assertCount(0, Http::recorded());
        config(['services.bale.webhook_secret' => null]);                  // no env value: the secret is derived from APP_KEY and the token
        $derived = \App\Domain\Messenger\Providers::baleWebhookSecret();
        $this->assertSame(64, strlen($derived));
        $this->update(['message' => []], self::SECRET)->assertNotFound();
        $this->update(['message' => []], $derived)->assertOk();
        config(['services.bale.webhook_secret' => 'short']);               // a weak explicit value is ignored, not used
        $this->update(['message' => []], 'short')->assertNotFound();
    }

    public function test_duplicate_update_id_is_applied_once(): void
    {
        $this->fakeBale();
        $this->sendStart($this->startBale());
        $this->sendContact('09121234567');
        $cb = ['callback_query' => ['id' => 'cb', 'from' => $this->sender(), 'data' => 'ok:'.$this->pendingId(), 'message' => ['message_id' => 9, 'chat' => ['id' => 555, 'type' => 'private']]]];
        $before = count(Http::recorded());
        $this->update($cb, self::SECRET, 4242)->assertOk();
        $after = count(Http::recorded());
        $this->assertGreaterThan($before, $after);
        $this->update($cb, self::SECRET, 4242)->assertOk();               // redelivery of the same update
        $this->assertCount($after, Http::recorded(), 'no second reaction');
        $this->assertSame(1, DB::table('messenger_updates')->where('update_id', 4242)->count());
    }

    public function test_updates_of_groups_and_bots_are_ignored_and_a_user_cannot_flood(): void
    {
        $this->fakeBale();
        $this->update(['message' => ['from' => $this->sender(), 'chat' => ['id' => -5, 'type' => 'group'], 'text' => '/start abc']])->assertOk();
        $this->update(['message' => ['from' => ['id' => 1, 'is_bot' => true], 'chat' => ['id' => 1, 'type' => 'private'], 'text' => 'hi']])->assertOk();
        $this->assertCount(0, Http::recorded());
        for ($i = 0; $i < 30; $i++) {
            $this->update(['message' => ['from' => $this->sender(888), 'chat' => ['id' => 888, 'type' => 'private'], 'text' => 'hello']])->assertOk();
        }
        $this->assertCount(20, Http::recorded(), 'per messenger user limit: 20 updates a minute');
    }

    public function test_starting_requests_is_rate_limited_per_address(): void
    {
        $this->fakeBale();
        for ($i = 0; $i < 12; $i++) {
            $this->post('/auth/bale/start')->assertRedirect('/auth/bale');
        }
        $this->post('/auth/bale/start')->assertStatus(429);
    }

    public function test_bot_api_calls_time_out_and_retry_boundedly_without_leaking_the_token(): void
    {
        Http::fake(['tapi.bale.ai/*' => Http::response('boom', 500)]);
        try {
            (new BotApi('bale'))->call('sendMessage', ['chat_id' => 1, 'text' => 'x']);
            $this->fail('expected an exception');
        } catch (\RuntimeException $e) {
            $this->assertStringNotContainsString('secret-token', $e->getMessage());
        }
        $this->assertCount(3, Http::recorded());                           // one try and two retries, never more
        Http::assertSent(fn (HttpRequest $r) => str_starts_with($r->url(), 'https://tapi.bale.ai/bot111:secret-token/sendMessage'));
    }

    // ---- phone de-duplication ----

    public function test_a_known_phone_signs_into_the_existing_account_and_attaches_the_identity(): void
    {
        $this->fakeBale();
        $existing = User::factory()->create(['name' => 'Sara', 'email' => 'sara@example.test', 'phone' => '+989121234567', 'phone_verified_at' => now()]);
        $this->sendStart($this->startBale());
        $this->sendContact('۰۹۱۲۱۲۳۴۵۶۷');                                // Persian digits, local form
        $text = collect($this->botCalls())->last()[1]['text'];
        $this->assertStringContainsString('S***', $text, 'the bot shows which account is being entered');
        $this->assertStringNotContainsString('sara@example.test', $text);
        $this->press('ok:'.$this->pendingId());
        $this->post('/auth/bale/complete')->assertRedirect();
        $this->assertAuthenticatedAs($existing);
        $this->assertSame(1, User::query()->count());
        $this->assertDatabaseHas('user_identities', ['user_id' => $existing->id, 'provider' => 'bale', 'provider_user_id' => '555']);
        $this->assertDatabaseHas('audit_log', ['action' => 'user.identity_linked', 'subject_id' => (string) $existing->id]);
    }

    public function test_same_person_on_both_messengers_ends_up_with_one_account(): void
    {
        $this->fakeBale();
        $this->baleConversation($this->startBale());
        $this->post('/auth/bale/complete');
        $this->post('/logout');
        $this->flushSession();

        $this->telegramFlow('tg-1', ['phone_number' => '989121234567'])->assertRedirect('/auth/telegram/confirm');
        $this->get('/auth/telegram/confirm')->assertOk()->assertSee('S***');
        $this->post('/auth/telegram/confirm')->assertRedirect();
        $this->assertAuthenticated();
        $this->assertSame(1, User::query()->count());
        $this->assertSame(['bale', 'telegram'], DB::table('user_identities')->orderBy('provider')->pluck('provider')->all());
    }

    public function test_a_known_identity_wins_and_a_phone_is_unique(): void
    {
        $this->fakeBale();
        $a = User::factory()->create(['phone' => '+989121234567', 'phone_verified_at' => now()]);
        $b = User::factory()->create(['phone' => '+989351112233', 'phone_verified_at' => now()]);
        DB::table('user_identities')->insert(['user_id' => $b->id, 'provider' => 'bale', 'provider_user_id' => '555', 'created_at' => now()]);
        $this->sendStart($this->startBale());                               // known identity: no contact step
        $this->assertSame('awaiting_confirm', DB::table('messenger_logins')->value('state'));
        $this->press('ok:'.$this->pendingId());
        $this->post('/auth/bale/complete');
        $this->assertAuthenticatedAs($b);
        $this->assertSame('+989121234567', $a->fresh()->phone);
        $this->expectException(\Illuminate\Database\UniqueConstraintViolationException::class);
        DB::table('users')->where('id', $b->id)->update(['phone' => '+989121234567']);
    }

    public function test_an_account_already_linked_to_another_bale_user_is_not_taken_over_by_phone(): void
    {
        $this->fakeBale();
        $a = User::factory()->create(['phone' => '+989121234567', 'phone_verified_at' => now()]);
        DB::table('user_identities')->insert(['user_id' => $a->id, 'provider' => 'bale', 'provider_user_id' => '111', 'created_at' => now()]);
        $this->baleConversation($this->startBale(), '09121234567', 555);   // another Bale user claims the same (recycled) number
        $this->getJson('/auth/bale/status')->assertJsonPath('status', 'failed')->assertJsonPath('error', 'provider_taken');
        $this->assertGuest();
        $this->assertSame(1, DB::table('user_identities')->count());
    }

    public function test_signup_closed_blocks_new_messenger_accounts(): void
    {
        $this->fakeBale();
        Settings::set('signup.enabled', false);
        $this->baleConversation($this->startBale());
        $this->getJson('/auth/bale/status')->assertJsonPath('error', 'signup_closed');
        $this->assertSame(0, User::query()->count());
    }

    public function test_a_banned_account_cannot_sign_in(): void
    {
        $this->fakeBale();
        User::factory()->create(['phone' => '+989121234567', 'phone_verified_at' => now(), 'banned_at' => now()]);
        $this->baleConversation($this->startBale());
        $this->getJson('/auth/bale/status')->assertJsonPath('error', 'banned');
        $this->assertGuest();
    }

    // ---- Telegram (OIDC) ----

    /** @param array<string, mixed> $claims */
    private function idToken(array $claims, ?string $key = null): string
    {
        return JWT::encode($claims + ['iss' => 'https://oauth.telegram.org', 'aud' => '7654321', 'iat' => time(), 'exp' => time() + 600], $key ?? $this->privateKey, 'RS256', 'k1');
    }

    /**
     * Runs start + callback. $claims are extra id_token claims; $o tweaks what Telegram returns (nonce, state, token, error).
     *
     * @param  array<string, mixed>  $claims
     * @param  array<string, mixed>  $o
     */
    private function telegramFlow(string $sub, array $claims = [], array $o = [])
    {
        \Illuminate\Support\Facades\Cache::flush();                          // every helper call starts from fresh rate limits
        $loc = (string) $this->post('/auth/telegram')->assertRedirect()->headers->get('Location');
        parse_str((string) parse_url($loc, PHP_URL_QUERY), $q);
        $this->assertStringStartsWith('https://oauth.telegram.org/auth?', $loc);
        $this->assertSame('S256', $q['code_challenge_method']);
        $this->assertSame('https://oly.test/auth/telegram/callback', $q['redirect_uri']);
        $this->assertSame('openid profile phone', $q['scope']);
        $this->assertSame('7654321', $q['client_id']);
        $token = $o['token'] ?? $this->idToken($claims + ['sub' => $sub, 'name' => 'Sara T', 'nonce' => $o['nonce'] ?? $q['nonce']]);
        $this->tgToken = $token;
        $params = isset($o['error']) ? ['error' => $o['error'], 'state' => $q['state']] : ['code' => 'the-code', 'state' => $o['state'] ?? $q['state']];

        return $this->get('/auth/telegram/callback?'.http_build_query($params));
    }

    public function test_telegram_signs_up_with_the_verified_phone(): void
    {
        $this->telegramFlow('tg-1', ['phone_number' => '989121234567'])->assertRedirect('/account');
        $this->assertAuthenticated();
        $u = User::query()->firstOrFail();
        $this->assertSame('+989121234567', $u->phone);
        $this->assertNull($u->email);
        $this->assertDatabaseHas('user_identities', ['user_id' => $u->id, 'provider' => 'telegram', 'provider_user_id' => 'tg-1']);
        Http::assertSent(function (HttpRequest $r) {
            return $r->url() === 'https://oauth.telegram.org/token' && str_starts_with($r->header('Authorization')[0] ?? '', 'Basic ')
                && $r['grant_type'] === 'authorization_code' && $r['code'] === 'the-code' && strlen($r['code_verifier']) >= 43;
        });
    }

    public function test_telegram_without_phone_signs_in_only_a_known_identity(): void
    {
        $this->telegramFlow('tg-new')->assertRedirect('/login')->assertSessionHasErrors('messenger');
        $this->assertGuest();
        $this->assertSame(0, User::query()->count(), 'no account without a phone number');

        $u = User::factory()->create(['phone' => '+989121234567']);
        DB::table('user_identities')->insert(['user_id' => $u->id, 'provider' => 'telegram', 'provider_user_id' => 'tg-known', 'created_at' => now()]);
        $this->telegramFlow('tg-known')->assertRedirect('/account');
        $this->assertAuthenticatedAs($u);
    }

    public function test_telegram_callback_validates_state_nonce_audience_issuer_expiry_signature_and_denial(): void
    {
        $ok = ['phone_number' => '989121234567'];
        $this->telegramFlow('tg-1', $ok, ['state' => 'forged'])->assertRedirect('/login')->assertSessionHasErrors('messenger');
        $this->telegramFlow('tg-1', $ok, ['nonce' => 'other'])->assertRedirect('/login');
        $this->telegramFlow('tg-1', $ok + ['aud' => '999'])->assertRedirect('/login');
        $this->telegramFlow('tg-1', $ok + ['iss' => 'https://evil.test'])->assertRedirect('/login');
        $this->telegramFlow('tg-1', $ok + ['exp' => time() - 3600])->assertRedirect('/login');
        $evil = openssl_pkey_new(['private_key_bits' => 2048]);
        openssl_pkey_export($evil, $evilPem);
        $this->telegramFlow('tg-1', [], ['token' => $this->idToken(['sub' => 'tg-1', 'phone_number' => '989121234567', 'nonce' => 'x'], $evilPem)])->assertRedirect('/login');
        $this->telegramFlow('tg-1', [], ['error' => 'access_denied'])->assertRedirect('/login');
        $this->assertGuest();
        $this->assertSame(0, User::query()->count());
        $this->get('/auth/telegram/callback?code=x&state=y')->assertRedirect('/login');   // no pending start in this session
    }

    public function test_telegram_callback_cannot_be_replayed(): void
    {
        $this->telegramFlow('tg-1', ['phone_number' => '989121234567'])->assertRedirect('/account');
        $this->post('/logout');
        $this->get('/auth/telegram/callback?code=the-code&state=anything')->assertRedirect('/login');
        $this->assertGuest();
    }

    // ---- linking and unlinking ----

    public function test_signed_in_user_links_bale_and_can_unlink_it_while_another_method_remains(): void
    {
        $this->fakeBale();
        $u = User::factory()->create(['email' => 'ada@example.test', 'password' => 'long enough pass']);
        $this->actingAs($u);
        $nonce = $this->startBale();
        $this->assertSame('link', DB::table('messenger_logins')->value('mode'));
        $this->baleConversation($nonce);
        $this->post('/auth/bale/complete')->assertRedirect('/account');
        $this->assertDatabaseHas('user_identities', ['user_id' => $u->id, 'provider' => 'bale']);
        $this->assertSame('+989121234567', $u->fresh()->phone);
        $this->actingAs($u->fresh())->get('/account')->assertOk()->assertSee('+98912***4567');

        $this->post('/account/identities/bale/unlink')->assertSessionHasNoErrors();   // the password remains
        $this->assertDatabaseMissing('user_identities', ['provider' => 'bale']);
        $this->assertDatabaseHas('audit_log', ['action' => 'user.identity_unlinked']);
    }

    public function test_the_last_sign_in_method_cannot_be_unlinked(): void
    {
        $this->fakeBale();
        $this->baleConversation($this->startBale());
        $this->post('/auth/bale/complete');
        $this->post('/account/profile/username', ['username' => 'sara_t']);
        $this->post('/account/identities/bale/unlink')->assertSessionHasErrors('messenger');
        $this->assertSame(1, DB::table('user_identities')->count());
        $u = User::query()->firstOrFail();
        DB::table('user_identities')->insert(['user_id' => $u->id, 'provider' => 'telegram', 'provider_user_id' => 't', 'created_at' => now()]);
        $this->post('/account/identities/bale/unlink')->assertSessionHasNoErrors();
        $this->assertSame(['telegram'], DB::table('user_identities')->pluck('provider')->all());
        $this->post('/account/identities/telegram/unlink')->assertSessionHasErrors('messenger');
    }

    public function test_linking_refuses_an_identity_or_phone_owned_by_another_account(): void
    {
        $this->fakeBale();
        $other = User::factory()->create(['phone' => '+989121234567']);
        DB::table('user_identities')->insert(['user_id' => $other->id, 'provider' => 'bale', 'provider_user_id' => '555', 'created_at' => now()]);
        $me = User::factory()->create(['email' => 'me@example.test', 'password' => 'long enough pass']);
        $this->actingAs($me);
        $this->baleConversation($this->startBale());
        $this->getJson('/auth/bale/status')->assertJsonPath('error', 'identity_taken');

        DB::table('user_identities')->delete();
        $this->baleConversation($this->startBale(), '09121234567', 556);
        $this->getJson('/auth/bale/status')->assertJsonPath('error', 'phone_taken');
        $this->assertSame(0, DB::table('user_identities')->count());
    }

    public function test_telegram_link_from_the_account_page(): void
    {
        $u = User::factory()->create(['email' => 'ada@example.test', 'password' => 'long enough pass']);
        $this->actingAs($u);
        $this->telegramFlow('tg-9', ['phone_number' => '989351112233'])->assertRedirect('/account');
        $this->assertDatabaseHas('user_identities', ['user_id' => $u->id, 'provider' => 'telegram', 'provider_user_id' => 'tg-9']);
        $this->assertSame('+989351112233', $u->fresh()->phone);
    }

    public function test_a_messenger_is_hidden_when_not_configured(): void
    {
        $this->get('/login')->assertSee('/auth/telegram')->assertSee('/auth/bale/start');
        config(['services.bale.token' => null, 'services.telegram.client_secret' => '']);
        $this->get('/login')->assertDontSee('/auth/telegram')->assertDontSee('/auth/bale/start');
        $this->post('/auth/bale/start')->assertNotFound();
        $this->post('/auth/telegram')->assertNotFound();
    }

    // ---- desktop / mobile device flow (the apps open /device in a browser or Custom Tab) ----

    /** A device app shows a code, the user opens /device?code=... signed out, signs in with a messenger and lands back on the approval step. */
    private function deviceCode(): array
    {
        return $this->postJson('/api/v1/device/code', ['name' => 'Pixel', 'platform' => 'android'])->assertCreated()->json();
    }

    public function test_device_flow_continues_to_the_approval_step_after_bale_sign_in(): void
    {
        $this->fakeBale();
        $code = $this->deviceCode();
        $this->get('/device?code='.$code['user_code'])->assertRedirect('/login');
        $this->get('/login')->assertOk()->assertSee('/auth/bale/start');
        $this->baleConversation($this->startBale());
        $this->post('/auth/bale/complete')->assertRedirect(url('/device?code='.$code['user_code']));   // not /account
        // A brand-new messenger account has no username yet: the picker comes first, then the approval step.
        $this->get('/device?code='.$code['user_code'])->assertRedirect('/account/profile');
        $this->post('/account/profile/username', ['username' => 'sara_dev'])->assertRedirect(url('/device?code='.$code['user_code']));
        $this->get('/device?code='.$code['user_code'])->assertOk()->assertSee($code['user_code']);
        $this->post('/device', ['user_code' => $code['user_code'], 'action' => 'approve'])->assertSessionHas('status', 'device.approved');
        $this->postJson('/api/v1/device/token', ['device_code' => $code['device_code']])->assertOk()->assertJsonStructure(['access_token']);
        $this->assertSame(1, DB::table('devices')->count());
    }

    public function test_device_flow_continues_to_the_approval_step_after_telegram_sign_in(): void
    {
        $code = $this->deviceCode();
        $this->get('/device?code='.$code['user_code'])->assertRedirect('/login');
        $this->telegramFlow('tg-d', ['phone_number' => '989121234567'])->assertRedirect(url('/device?code='.$code['user_code']));
        $this->assertAuthenticated();
        $this->get('/device?code='.$code['user_code'])->assertRedirect('/account/profile');   // the browser follows the redirect to /device and is sent to the picker
        $this->post('/account/profile/username', ['username' => 'tg_dev'])->assertRedirect(url('/device?code='.$code['user_code']));
        $this->get('/device?code='.$code['user_code'])->assertOk();     // an email-less account passes the `verified` gate
    }

    public function test_the_binding_cookie_is_lax_so_the_return_from_telegram_keeps_the_session(): void
    {
        $this->assertSame('lax', config('session.same_site'));          // Strict would drop the session on the top-level redirect back from oauth.telegram.org
    }

    public function test_wait_page_opens_the_app_directly_on_phones_and_shows_the_qr_box_for_scripting(): void
    {
        $this->fakeBale();
        $nonce = $this->startBale();
        $this->get('/auth/bale')->assertOk()->assertSee('id="qr-box"', false)->assertDontSee('target="_blank"', false)
            ->assertSee('href="https://ble.ir/oly_bot?start='.$nonce.'"', false)->assertSee('/assets/messenger.js', false);
    }

    // ---- accounts without an email ----

    public function test_an_email_less_account_works_everywhere_an_email_was_assumed(): void
    {
        $this->post('/forgot-password', ['email' => 'nobody@example.test'])->assertSessionHas('status');   // unknown address, same answer
        $u = User::factory()->create(['email' => null, 'password' => null, 'email_verified_at' => null, 'phone' => '+989121234567', 'phone_verified_at' => now(), 'name' => 'Sara']);
        $this->actingAs($u);
        $this->get('/account')->assertOk();
        $this->get('/device')->assertOk();                                  // the `verified` middleware accepts the verified phone
        $this->getJson('/api/v1/me')->assertOk()->assertJsonPath('email', null);
        $u->sendEmailVerificationNotification();                            // a no-op, must not throw
        $this->get('/account/export')->assertOk();

        $admin = User::factory()->create(['role' => 'admin', 'totp_confirmed_at' => now()]);               // staff need a password to confirm sensitive actions
        $this->actingAs($admin)->withSession(['admin_2fa' => true, 'admin_confirmed_at' => time()]);
        $this->post('/admin/users/'.$u->id.'/role', ['role' => 'moderator'])->assertSessionHasErrors('role');
        $this->get('/admin/users')->assertOk()->assertSee('+98912***4567');
    }

    public function test_deleting_an_email_less_account_removes_the_phone_and_identities(): void
    {
        $this->fakeBale();
        $this->baleConversation($this->startBale());
        $this->post('/auth/bale/complete');
        $this->post('/account/delete', ['mode' => 'anonymise', 'confirm_word' => 'nope'])->assertSessionHasErrors('password');
        $this->post('/account/delete', ['mode' => 'anonymise', 'confirm_word' => 'DELETE'])->assertRedirect('/');
        $this->assertSame(0, User::query()->whereNotNull('phone')->count());   // only the anonymised-contributions placeholder may remain
        $this->assertSame(0, DB::table('user_identities')->count());
    }

    public function test_phones_are_normalised_by_one_function_before_every_lookup_and_write(): void
    {
        $u = User::factory()->create(['phone' => '۰۹۱۲۱۲۳۴۵۶۷']);
        $this->assertSame('+989121234567', $u->fresh()->phone);
        $this->fakeBale();
        // Bale sends the number in one shape, Telegram in another, a human typed a third: all the same person.
        $this->sendStart($this->startBale());
        $this->sendContact("+98 912\u{200c}123-4567");
        $this->press('ok:'.$this->pendingId());
        $this->post('/auth/bale/complete');
        $this->assertAuthenticatedAs($u);
        $this->post('/logout');
        $this->flushSession();
        $this->telegramFlow('tg-7', ['phone_number' => '9121234567'])->assertRedirect('/auth/telegram/confirm');
        $this->post('/auth/telegram/confirm');
        $this->assertAuthenticatedAs($u);
        $this->assertSame(1, User::query()->whereNotNull('phone')->count());
    }

    public function test_the_unique_email_still_holds_and_many_null_emails_do_not_collide(): void
    {
        User::factory()->count(3)->create(['email' => null, 'password' => null]);
        $this->assertSame(3, User::query()->whereNull('email')->count());
        User::factory()->create(['email' => 'dup@example.test']);
        $this->expectException(\Illuminate\Database\UniqueConstraintViolationException::class);
        User::factory()->create(['email' => 'dup@example.test']);
    }

    public function test_old_requests_and_updates_are_pruned(): void
    {
        DB::table('messenger_logins')->insert(['nonce_hash' => str_repeat('a', 64), 'browser_hash' => str_repeat('b', 64), 'provider' => 'bale', 'mode' => 'login', 'phone' => '+989121234567', 'expires_at' => now()->subHours(2)]);
        DB::table('messenger_updates')->insert(['provider' => 'bale', 'update_id' => 1, 'created_at' => now()->subDays(4)]);
        LoginRequests::prune();
        $this->assertSame(0, DB::table('messenger_logins')->count());
        $this->assertSame(0, DB::table('messenger_updates')->count());
    }
}
