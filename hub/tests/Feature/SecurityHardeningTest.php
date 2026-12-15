<?php

namespace Tests\Feature;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Captcha\FakeCaptcha;
use App\Domain\Releases\MirrorAssets;
use App\Domain\Releases\ReleaseCatalog;
use App\Domain\Releases\ReleaseSync;
use App\Domain\Releases\ReleaseUrl;
use App\Domain\Releases\SafeDownloader;
use App\Domain\Site\Settings;
use App\Domain\Site\Totp;
use App\Models\User;
use App\Providers\AppServiceProvider;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\Factory as HttpFactory;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\Facades\Storage;
use Laravel\Socialite\Facades\Socialite;
use Laravel\Socialite\Two\User as SocialUser;
use RuntimeException;
use Tests\TestCase;

/** Regression tests for the security review of the Hub (captcha, Google linking, client IP, release downloads, sessions). */
class SecurityHardeningTest extends TestCase
{
    use RefreshDatabase;

    private const PASS = 'long enough pass';

    // ---- H2: captcha cannot be skipped with a fake bearer header ----

    /** @return array<string, string> */
    private function signup(string $email = 'eve@example.test'): array
    {
        return ['name' => 'Eve', 'email' => $email, 'password' => self::PASS, 'password_confirmation' => self::PASS];
    }

    public function test_a_bare_bearer_header_does_not_skip_the_captcha_on_web_routes(): void
    {
        Settings::set('captcha.signup', true);
        Settings::set('captcha.reset', true);
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $this->withHeader('Authorization', 'Bearer x')->post('/register', $this->signup())->assertSessionHasErrors('captcha');
        $this->assertDatabaseMissing('users', ['email' => 'eve@example.test']);
        $this->withHeader('Authorization', 'Bearer x')->post('/forgot-password', ['email' => 'a@example.test'])->assertSessionHasErrors('captcha');
        $user = User::factory()->unverified()->create();
        $this->actingAs($user)->withHeader('Authorization', 'Bearer x')->post('/email/verification-notification')->assertRedirect();
        Settings::set('captcha.verify_resend', true);
        $this->withHeader('Authorization', 'Bearer x')->post('/email/verification-notification')->assertSessionHasErrors('captcha');
    }

    public function test_even_a_genuine_token_does_not_skip_the_captcha_on_web_routes(): void
    {
        Settings::set('captcha.signup', true);
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $token = User::factory()->create()->createToken('t')->plainTextToken;
        $this->withHeader('Authorization', 'Bearer '.$token)->post('/register', $this->signup())->assertSessionHasErrors('captcha');
    }

    public function test_only_a_valid_sanctum_token_on_an_api_route_is_exempt(): void
    {
        Settings::set('captcha.signup', true);
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        Route::middleware(['api', 'auth:sanctum', 'captcha:signup'])->post('api/__captcha_authed', fn () => 'ok');
        Route::middleware(['api', 'captcha:signup'])->post('api/__captcha_open', fn () => 'ok');
        $token = User::factory()->create()->createToken('t')->plainTextToken;

        $this->withHeader('Authorization', 'Bearer '.$token)->postJson('/api/__captcha_authed')->assertOk();
        $this->app['auth']->forgetGuards();
        $this->withHeader('Authorization', 'Bearer junk')->postJson('/api/__captcha_open')->assertStatus(422);
        $this->app['auth']->forgetGuards();
        $this->withoutHeader('Authorization')->postJson('/api/__captcha_open')->assertStatus(422);
    }

    // ---- H3: Google sign-in cannot take over a password account ----

    private function google(string $sub, string $email, bool $verified, string $name = 'G User'): void
    {
        Settings::set('google.enabled', true);
        config(['services.google.client_id' => 'id', 'services.google.client_secret' => 'secret']);
        $u = (new SocialUser)->setRaw(['sub' => $sub, 'email' => $email, 'email_verified' => $verified])->map(['id' => $sub, 'name' => $name, 'email' => $email]);
        Socialite::shouldReceive('driver->user')->andReturn($u);
    }

    public function test_unverified_google_email_is_refused(): void
    {
        $this->google('g-1', 'new@example.test', false);
        $this->get('/auth/google/callback')->assertRedirect('/login')->assertSessionHasErrors('email');
        $this->assertGuest();
        $this->assertDatabaseMissing('users', ['email' => 'new@example.test']);
    }

    public function test_google_creates_a_verified_account_for_a_new_email(): void
    {
        $this->google('g-1', 'New@Example.test', true);
        $this->get('/auth/google/callback')->assertRedirect();
        $this->assertAuthenticated();
        $u = User::where('email', 'new@example.test')->firstOrFail();
        $this->assertNotNull($u->email_verified_at);
        $this->assertSame('g-1', $u->google_id);
    }

    public function test_google_links_to_an_already_verified_local_account(): void
    {
        $user = User::factory()->create(['email' => 'ada@example.test', 'password' => self::PASS]);
        $token = $user->createToken('desktop');
        $this->google('g-2', 'ada@example.test', true);
        $this->get('/auth/google/callback')->assertRedirect();
        $this->assertAuthenticatedAs($user);
        $this->assertSame('g-2', $user->fresh()->google_id);
        $this->assertTrue(Hash::check(self::PASS, $user->fresh()->password), 'the password of a verified account is left alone');
        $this->assertSame(1, $user->tokens()->count());
        $this->assertNotNull($token);
    }

    public function test_google_takes_over_an_unverified_password_account_safely(): void
    {
        config(['session.driver' => 'database']);   // browser sessions live in the table; the attacker's must die
        $victimEmail = 'victim@example.test';
        // The attacker pre-registered the victim's address with a password and is signed in everywhere.
        $squat = User::factory()->unverified()->create(['email' => $victimEmail, 'password' => 'attacker password 1']);
        $squat->createToken('attacker app');
        DB::table('sessions')->insert(['id' => 'attackersession', 'user_id' => $squat->id, 'ip_address' => '1.1.1.1', 'user_agent' => 'x', 'payload' => '', 'last_activity' => time()]);

        $this->google('g-victim', $victimEmail, true);
        $this->get('/auth/google/callback')->assertRedirect();

        $fresh = $squat->fresh();
        $this->assertNotNull($fresh->email_verified_at);
        $this->assertSame('g-victim', $fresh->google_id);
        $this->assertFalse(Hash::check('attacker password 1', $fresh->password), 'the attacker password is dead');
        $this->assertSame(0, $fresh->tokens()->count());
        $this->assertDatabaseMissing('sessions', ['id' => 'attackersession']);
        $this->assertDatabaseHas('audit_log', ['action' => 'user.google_takeover', 'subject_id' => (string) $squat->id]);
        $this->post('/logout');
        $this->post('/login', ['email' => $victimEmail, 'password' => 'attacker password 1'])->assertSessionHasErrors('email');
    }

    public function test_google_refuses_an_account_linked_to_a_different_google_user(): void
    {
        User::factory()->create(['email' => 'ada@example.test', 'google_id' => 'someone-else']);
        $this->google('g-2', 'ada@example.test', true);
        $this->get('/auth/google/callback')->assertRedirect('/login')->assertSessionHasErrors('email');
        $this->assertGuest();
    }

    // ---- M2: client address behind Cloudflare -> Caddy -> Hub ----

    private function ipAs(string $peer, array $headers): string
    {
        $this->app['router']->get('/__ip', fn (Request $r) => $r->ip());

        return (string) $this->withServerVariables(['REMOTE_ADDR' => $peer])->get('/__ip', $headers)->getContent();
    }

    public function test_cloudflare_header_is_used_when_caddy_forwards_a_cloudflare_edge(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16']]);
        // Caddy (172.18.0.5) saw the Cloudflare edge 104.16.0.1 as its peer and recorded it in X-Forwarded-For.
        $this->assertSame('203.0.113.50', $this->ipAs('172.18.0.5', ['X-Forwarded-For' => '104.16.0.1', 'CF-Connecting-IP' => '203.0.113.50']));
        $this->assertSame('2001:db8::7', $this->ipAs('172.18.0.5', ['X-Forwarded-For' => '2606:4700::5', 'CF-Connecting-IP' => '2001:db8::7']));
    }

    public function test_cloudflare_header_is_ignored_when_the_forwarded_hop_is_not_cloudflare(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16']]);
        // Reached Caddy directly, bypassing Cloudflare: the visitor cannot choose their address with a header.
        $this->assertSame('198.51.100.9', $this->ipAs('172.18.0.5', ['X-Forwarded-For' => '198.51.100.9', 'CF-Connecting-IP' => '1.2.3.4']));
    }

    public function test_invalid_or_missing_cloudflare_header_falls_back_to_the_forwarded_hop(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16']]);
        $this->assertSame('104.16.0.1', $this->ipAs('172.18.0.5', ['X-Forwarded-For' => '104.16.0.1', 'CF-Connecting-IP' => 'junk']));
        $this->assertSame('104.16.0.1', $this->ipAs('172.18.0.5', ['X-Forwarded-For' => '104.16.0.1']));
    }

    public function test_forged_headers_from_an_untrusted_peer_are_ignored(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16']]);
        $spoof = ['X-Forwarded-For' => '104.16.0.1', 'CF-Connecting-IP' => '1.2.3.4'];
        $this->assertSame('198.51.100.7', $this->ipAs('198.51.100.7', $spoof));
        $this->assertSame('172.19.0.2', $this->ipAs('172.19.0.2', $spoof));   // a docker peer outside the trusted subnet
    }

    public function test_a_forged_chain_cannot_hide_behind_cloudflare(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16']]);
        // The rightmost hop is what Caddy saw; whatever the client prepended to the left is never trusted.
        $this->assertSame('198.51.100.9', $this->ipAs('172.18.0.5', ['X-Forwarded-For' => '104.16.0.1, 198.51.100.9', 'CF-Connecting-IP' => '1.2.3.4']));
    }

    // ---- M3: release downloads ----

    private function allowedUrl(string $file = 'Pisheyar_1.0.0_x64-setup.exe'): string
    {
        return 'https://github.com/'.config('hub.github_repo').'/releases/download/v1.0.0/'.$file;
    }

    public function test_release_url_allowlist(): void
    {
        $this->assertTrue(ReleaseUrl::isReleaseAsset($this->allowedUrl()));
        foreach ([
            'http://github.com/'.config('hub.github_repo').'/releases/download/v1/a.exe',
            'https://evil.test/'.config('hub.github_repo').'/releases/download/v1/a.exe',
            'https://github.com.evil.test/'.config('hub.github_repo').'/releases/download/v1/a.exe',
            'https://github.com/other/repo/releases/download/v1/a.exe',
            'https://user:pw@github.com/'.config('hub.github_repo').'/releases/download/v1/a.exe',
            'https://github.com:8443/'.config('hub.github_repo').'/releases/download/v1/a.exe',
            'https://github.com/'.config('hub.github_repo').'/releases/download/../../x',
            'https://169.254.169.254/latest/meta-data',
            'file:///etc/passwd', '',
        ] as $bad) {
            $this->assertFalse(ReleaseUrl::isReleaseAsset($bad), $bad);
        }
        $this->assertTrue(ReleaseUrl::isAllowedHop('https://objects.githubusercontent.com/x'));
        $this->assertTrue(ReleaseUrl::isAllowedHop('https://release-assets.githubusercontent.com/x'));
        $this->assertFalse(ReleaseUrl::isAllowedHop('http://objects.githubusercontent.com/x'));
        $this->assertFalse(ReleaseUrl::isAllowedHop('https://evil.githubusercontent.com/x'));
        $this->assertFalse(ReleaseUrl::isAllowedHop('https://127.0.0.1/x'));
        $this->assertSame('https://fallback.test', ReleaseUrl::safeOr('javascript:alert(1)', 'https://fallback.test'));
    }

    public function test_downloader_follows_only_allowed_redirects_and_caps_the_body(): void
    {
        $url = $this->allowedUrl();
        Http::fake([
            'github.com/*' => fn () => Http::response('', 302, ['Location' => 'https://objects.githubusercontent.com/blob/1']),
            'objects.githubusercontent.com/*' => fn () => Http::response(str_repeat('a', 1000)),   // a fresh body per request
        ]);
        $h = fopen('php://temp', 'w+b');
        $this->assertTrue((new SafeDownloader)->fetch($url, $h, 2000));
        $this->assertSame(1000, ftell($h));

        $h = fopen('php://temp', 'w+b');
        $this->assertFalse((new SafeDownloader)->fetch($url, $h, 500), 'a body over the cap is refused');
        $this->assertLessThanOrEqual(500, ftell($h));

        Http::swap(new HttpFactory);   // drop the earlier stubs
        Http::fake(['github.com/*' => Http::response('', 302, ['Location' => 'http://169.254.169.254/latest/meta-data'])]);
        $this->assertFalse((new SafeDownloader)->fetch($url, fopen('php://temp', 'w+b'), 2000));
        Http::swap(new HttpFactory);   // drop the earlier stubs
        Http::fake(['github.com/*' => Http::response('', 302, ['Location' => 'https://evil.test/x'])]);
        $this->assertFalse((new SafeDownloader)->fetch($url, fopen('php://temp', 'w+b'), 2000));
        Http::swap(new HttpFactory);   // drop the earlier stubs
        Http::fake(['github.com/*' => Http::response('', 302, ['Location' => 'https://github.com/other/repo/releases/download/v1/a'])]);
        $this->assertFalse((new SafeDownloader)->fetch($url, fopen('php://temp', 'w+b'), 2000), 'another repository on the same host is not allowed');
        Http::assertNotSent(fn ($r) => str_contains($r->url(), '169.254.169.254') || str_contains($r->url(), 'evil.test'));
    }

    public function test_downloader_refuses_a_non_allowlisted_initial_url_without_a_request(): void
    {
        Http::fake();
        $this->assertFalse((new SafeDownloader)->fetch('https://evil.test/a.exe', fopen('php://temp', 'w+b'), 100));
        Http::assertNothingSent();
    }

    public function test_release_sync_stores_only_allowlisted_assets_and_ignores_a_hostile_sums_url(): void
    {
        $good = $this->allowedUrl();
        Http::fake([
            'api.github.com/*' => Http::response(['tag_name' => 'v1.0.0', 'assets' => [
                ['name' => 'Pisheyar_1.0.0_x64-setup.exe', 'size' => 10, 'browser_download_url' => $good],
                ['name' => 'Pisheyar_1.0.0_amd64.deb', 'size' => 10, 'browser_download_url' => 'https://evil.test/Pisheyar_1.0.0_amd64.deb'],
                ['name' => 'SHA256SUMS', 'size' => 10, 'browser_download_url' => 'http://169.254.169.254/sums'],
            ]]),
        ]);
        $this->assertTrue(app(ReleaseSync::class)->sync());
        $this->assertSame(['Pisheyar_1.0.0_x64-setup.exe'], DB::table('release_assets')->pluck('name')->all());
        Http::assertNotSent(fn ($r) => str_contains($r->url(), '169.254.169.254'));
    }

    public function test_catalog_never_renders_a_foreign_url_stored_earlier(): void
    {
        $id = DB::table('releases')->insertGetId(['tag' => 'v1', 'version' => '1', 'prerelease' => false, 'published_at' => now(), 'synced_at' => now(), 'source' => 'github', 'pinned' => false, 'hidden' => false]);
        DB::table('release_assets')->insert(['release_id' => $id, 'name' => 'Pisheyar_1_x64-setup.exe', 'size' => 1, 'url' => 'javascript:alert(1)', 'platform' => 'windows', 'arch' => 'x64', 'kind' => 'exe', 'visible' => true, 'mirror' => false]);
        $asset = app(ReleaseCatalog::class)->latest()['assets'][0];
        $this->assertStringStartsWith('https://github.com/', $asset['url']);
        $this->assertStringStartsWith('https://github.com/', $asset['github_url']);
    }

    public function test_mirroring_checks_host_size_and_hash(): void
    {
        Storage::fake('local');
        $body = str_repeat('x', 100);
        $id = DB::table('releases')->insertGetId(['tag' => 'v1', 'version' => '1', 'prerelease' => false, 'published_at' => now(), 'synced_at' => now(), 'source' => 'github', 'pinned' => false, 'hidden' => false]);
        $asset = fn (string $name, string $url, int $size, string $sha) => DB::table('release_assets')->insertGetId([
            'release_id' => $id, 'name' => $name, 'size' => $size, 'sha256' => $sha, 'url' => $url, 'platform' => 'windows', 'arch' => 'x64', 'kind' => 'exe', 'visible' => true, 'mirror' => true,
        ]);
        $ok = $asset('Pisheyar_1_x64-setup.exe', $this->allowedUrl(), 100, hash('sha256', $body));
        $evil = $asset('Pisheyar_2_x64-setup.exe', 'https://evil.test/a.exe', 100, hash('sha256', $body));
        $big = $asset('Pisheyar_3_x64-setup.exe', $this->allowedUrl('big.exe'), 50, hash('sha256', $body));   // declared 50, serves 100
        $bad = $asset('Pisheyar_4_x64-setup.exe', $this->allowedUrl('bad.exe'), 100, hash('sha256', 'other'));
        Http::fake(['github.com/*' => Http::response($body)]);

        $this->assertSame(1, app(MirrorAssets::class)->run());
        $this->assertNotNull(DB::table('release_assets')->where('id', $ok)->value('mirror_path'));
        foreach ([$evil, $big, $bad] as $id2) {
            $this->assertNull(DB::table('release_assets')->where('id', $id2)->value('mirror_path'));
        }
        Http::assertNotSent(fn ($r) => str_contains($r->url(), 'evil.test'));
    }

    // ---- M4: refuse to boot with debug in production ----

    public function test_production_refuses_debug_mode(): void
    {
        $original = $this->app['env'];
        try {
            $this->app['env'] = 'production';
            config(['app.debug' => false]);
            AppServiceProvider::refuseDebugInProduction($this->app);
            config(['app.debug' => true]);
            $this->expectException(RuntimeException::class);
            AppServiceProvider::refuseDebugInProduction($this->app);
        } finally {
            $this->app['env'] = $original;
        }
    }

    public function test_debug_is_allowed_outside_production(): void
    {
        config(['app.debug' => true]);
        AppServiceProvider::refuseDebugInProduction($this->app);
        $this->addToAssertionCount(1);
    }

    // ---- L: account lockout, moderator TOTP, reset, idempotency, token lifetime, https redirect ----

    public function test_one_account_is_locked_across_many_addresses(): void
    {
        $user = User::factory()->create(['email' => 'target@example.test', 'password' => self::PASS]);
        for ($i = 1; $i <= 15; $i++) {
            $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.'.$i])->post('/login', ['email' => 'target@example.test', 'password' => 'wrong'.$i])->assertSessionHasErrors('email');
        }
        // a fresh address with the right password is still refused while the account is locked
        $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.200'])->post('/login', ['email' => 'target@example.test', 'password' => self::PASS])->assertSessionHasErrors('email');
        $this->assertGuest();
        $this->assertNotNull($user);
        // other accounts are unaffected
        User::factory()->create(['email' => 'other@example.test', 'password' => self::PASS]);
        $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.201'])->post('/login', ['email' => 'other@example.test', 'password' => self::PASS])->assertRedirect();
        $this->assertAuthenticated();
    }

    public function test_moderators_need_two_factor_like_admins(): void
    {
        $mod = User::factory()->create(['role' => 'moderator']);
        $this->actingAs($mod)->get('/admin')->assertRedirect(route('admin.2fa.setup'));
        $this->get('/admin/reports')->assertRedirect(route('admin.2fa.setup'));
        $mod->forceFill(['totp_secret' => Crypt::encryptString('JBSWY3DPEHPK3PXP'), 'totp_confirmed_at' => now()])->save();
        $this->get('/admin/reports')->assertRedirect(route('admin.2fa.challenge'));
        $this->post('/admin/2fa', ['code' => Totp::code('JBSWY3DPEHPK3PXP')])->assertRedirect();
        $this->get('/admin/reports')->assertOk();
    }

    public function test_password_reset_ends_every_other_session_and_token(): void
    {
        config(['session.driver' => 'database']);
        $user = User::factory()->create(['email' => 'ada@example.test', 'password' => 'old password 123']);
        $user->createToken('desktop');
        DB::table('sessions')->insert(['id' => 'stolensession', 'user_id' => $user->id, 'ip_address' => '1.1.1.1', 'user_agent' => 'x', 'payload' => '', 'last_activity' => time()]);
        $token = Password::createToken($user);

        $this->post('/reset-password', ['token' => $token, 'email' => 'ada@example.test', 'password' => 'brand new pass 1', 'password_confirmation' => 'brand new pass 1'])->assertRedirect('/login');
        $this->assertSame(0, $user->tokens()->count());
        $this->assertDatabaseMissing('sessions', ['id' => 'stolensession']);
        $this->assertTrue(Hash::check('brand new pass 1', $user->fresh()->password));
    }

    public function test_an_abandoned_idempotency_claim_expires_in_minutes(): void
    {
        $calls = 0;
        Route::middleware(['api', 'auth:sanctum', 'idempotent'])->post('api/__idem', function () use (&$calls) {
            return response()->json(['n' => ++$calls]);
        });
        $user = User::factory()->create();
        $h = ['Idempotency-Key' => 'crashed-1'];
        $this->actingAs($user, 'sanctum')->postJson('/api/__idem', ['a' => 1], $h)->assertOk();

        // The process died before storing the response: status stays null.
        DB::table('idempotency_keys')->update(['status' => null, 'body' => null, 'created_at' => now()->subMinute()]);
        $this->postJson('/api/__idem', ['a' => 1], $h)->assertStatus(409);
        $this->assertSame(1, $calls);

        DB::table('idempotency_keys')->update(['created_at' => now()->subMinutes(10)]);
        $this->postJson('/api/__idem', ['a' => 1], $h)->assertOk()->assertJsonPath('n', 2);
        // and the retry now replays
        $this->postJson('/api/__idem', ['a' => 1], $h)->assertOk()->assertHeader('Idempotent-Replayed', 'true')->assertJsonPath('n', 2);
    }

    public function test_device_tokens_expire_after_inactivity_and_slide_when_used(): void
    {
        $user = User::factory()->create();
        $recent = $user->createToken('recent');
        $recent->accessToken->forceFill(['created_at' => now()->subDays(80)])->save();
        $stale = $user->createToken('stale');
        $stale->accessToken->forceFill(['created_at' => now()->subDays(100)])->save();

        $this->withHeader('Authorization', 'Bearer '.$stale->plainTextToken)->getJson('/api/v1/me')->assertUnauthorized();
        $this->app['auth']->forgetGuards();
        $this->withHeader('Authorization', 'Bearer '.$recent->plainTextToken)->getJson('/api/v1/me')->assertOk();
        $this->assertTrue($recent->accessToken->fresh()->created_at->gt(now()->subMinute()), 'a used token slides forward');
    }

    public function test_http_is_redirected_to_the_configured_host_only(): void
    {
        $original = $this->app['env'];
        try {
            $this->app['env'] = 'production';
            config(['app.url' => 'https://pisheyar.com']);
            $this->get('http://evil.test/login?next=1')->assertStatus(301)->assertRedirect('https://pisheyar.com/login?next=1');
            $this->get('http://evil.test//attacker.test/x')->assertStatus(301)->assertRedirect('https://pisheyar.com//attacker.test/x');
        } finally {
            $this->app['env'] = $original;
        }
    }

    // ---- direct fallback host (no Cloudflare): API and /up only ----

    public function test_fallback_host_serves_only_the_api_and_health(): void
    {
        config(['hub.api_fallback_hosts' => ['pisheyar.yaadestan.ir'], 'app.url' => 'https://pisheyar.com']);
        $this->get('http://pisheyar.yaadestan.ir/up')->assertOk();
        $this->getJson('http://pisheyar.yaadestan.ir/api/v1/leaderboard')->assertOk();
        foreach (['/', '/en/', '/download', '/login', '/register', '/admin', '/auth/google', '/auth/google/callback', '/account', '/email/verify/1/abc', '/reset-password/x', '/dl/1/a.exe', '/robots.txt', '/sitemap.xml'] as $path) {
            $this->get('http://pisheyar.yaadestan.ir'.$path)->assertNotFound();
        }
        $this->post('http://pisheyar.yaadestan.ir/login', [])->assertNotFound();
        // the main host is untouched
        $this->get('http://pisheyar.com/login')->assertOk();
    }

    public function test_fallback_host_never_redirects_and_generates_links_to_the_main_site(): void
    {
        $original = $this->app['env'];
        try {
            $this->app['env'] = 'production';
            config(['hub.api_fallback_hosts' => ['pisheyar.yaadestan.ir'], 'app.url' => 'https://pisheyar.com']);
            $this->get('http://pisheyar.yaadestan.ir/login')->assertNotFound();   // not a redirect to APP_URL
            $this->get('http://pisheyar.yaadestan.ir/')->assertNotFound();
            // a plain-http API call stays on the fallback name, never on another host
            $this->get('http://pisheyar.yaadestan.ir/api/v1/leaderboard')->assertStatus(301)->assertRedirect('https://pisheyar.yaadestan.ir/api/v1/leaderboard');
            // a forged Host that is not on the allowlist goes to APP_URL as before
            $this->get('http://pisheyar.yaadestan.ir.evil.test/api/v1/leaderboard')->assertRedirect('https://pisheyar.com/api/v1/leaderboard');
            $this->withHeader('X-Forwarded-Proto', 'https')->withServerVariables(['HTTPS' => 'on'])->postJson('https://pisheyar.yaadestan.ir/api/v1/device/code', ['name' => 'a', 'platform' => 'linux'])
                ->assertCreated()->assertJsonPath('verification_uri', 'https://pisheyar.com/device');
        } finally {
            $this->app['env'] = $original;
        }
    }

    public function test_fallback_host_ignores_cloudflare_headers_for_the_client_address(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16'], 'hub.api_fallback_hosts' => ['pisheyar.yaadestan.ir']]);
        $this->app['router']->get('/api/__ip', fn (Request $r) => $r->ip());
        $go = fn (array $h, string $peer = '172.18.0.5') => (string) $this->withServerVariables(['REMOTE_ADDR' => $peer])->get('http://pisheyar.yaadestan.ir/api/__ip', $h)->getContent();
        // Caddy's X-Forwarded-For is the visitor; a typed CF-Connecting-IP is ignored even with a Cloudflare-looking hop
        $this->assertSame('198.51.100.9', $go(['X-Forwarded-For' => '198.51.100.9', 'CF-Connecting-IP' => '1.2.3.4']));
        $this->assertSame('104.16.0.1', $go(['X-Forwarded-For' => '104.16.0.1', 'CF-Connecting-IP' => '1.2.3.4']));
        // a direct, untrusted peer cannot set anything
        $this->assertSame('198.51.100.7', $go(['X-Forwarded-For' => '1.1.1.1', 'CF-Connecting-IP' => '1.2.3.4'], '198.51.100.7'));
        // the Cloudflare-fronted host keeps using it
        $this->assertSame('203.0.113.50', (string) $this->withServerVariables(['REMOTE_ADDR' => '172.18.0.5'])->get('http://pisheyar.com/api/__ip', ['X-Forwarded-For' => '104.16.0.1', 'CF-Connecting-IP' => '203.0.113.50'])->getContent());
    }
}
