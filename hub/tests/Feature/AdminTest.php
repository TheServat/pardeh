<?php

namespace Tests\Feature;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Captcha\FakeCaptcha;
use App\Domain\Site\Cms;
use App\Domain\Site\Settings;
use App\Domain\Site\Totp;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class AdminTest extends TestCase
{
    use RefreshDatabase;

    private function admin(bool $twoFactor = true): User
    {
        $u = User::factory()->create(['role' => 'admin', 'password' => 'correct horse battery']);
        if ($twoFactor) {
            $u->forceFill(['totp_secret' => Crypt::encryptString('JBSWY3DPEHPK3PXP'), 'totp_confirmed_at' => now()])->save();
        }

        return $u;
    }

    /** @return array<string, mixed> */
    private function passed(): array
    {
        return ['admin_2fa' => true, 'admin_confirmed_at' => time()];
    }

    public function test_guests_and_normal_users_are_kept_out(): void
    {
        $this->get('/admin')->assertRedirect('/login');
        $this->actingAs(User::factory()->create())->get('/admin')->assertForbidden();
        $mod = User::factory()->create(['role' => 'moderator']);
        $mod->forceFill(['totp_secret' => Crypt::encryptString('JBSWY3DPEHPK3PXP'), 'totp_confirmed_at' => now()])->save();
        $this->actingAs($mod)->withSession(['admin_2fa' => true])->get('/admin/settings')->assertForbidden();   // a moderator, even with two-step, is not an admin
    }

    public function test_admin_without_two_factor_is_sent_to_setup_then_challenge(): void
    {
        $this->actingAs($this->admin(false))->get('/admin')->assertRedirect(route('admin.2fa.setup'));
        $admin = $this->admin();
        $this->actingAs($admin)->get('/admin')->assertRedirect(route('admin.2fa.challenge'));
        $this->post('/admin/2fa', ['code' => '000000'])->assertSessionHasErrors('code');
        $this->post('/admin/2fa', ['code' => Totp::code('JBSWY3DPEHPK3PXP')])->assertRedirect();
        $this->get('/admin')->assertOk();
        // the same code cannot be replayed in another session
        $this->flushSession();
        $this->actingAs($admin)->post('/admin/2fa', ['code' => Totp::code('JBSWY3DPEHPK3PXP')])->assertSessionHasErrors('code');
    }

    public function test_sensitive_action_needs_a_recent_password(): void
    {
        $admin = $this->admin();
        $this->actingAs($admin)->withSession(['admin_2fa' => true])->post('/admin/settings', [])->assertRedirect(route('admin.confirm'));
        $this->post('/admin/confirm', ['password' => 'wrong'])->assertSessionHasErrors('password');
        $this->post('/admin/confirm', ['password' => 'correct horse battery'])->assertRedirect();
        $this->post('/admin/users/'.$admin->id.'/role', ['role' => 'user'])->assertSessionHasErrors('role');   // last admin
        $this->assertSame('admin', $admin->fresh()->role);
    }

    public function test_settings_save_is_audited_and_changes_the_site(): void
    {
        $this->actingAs($this->admin())->withSession($this->passed())->post('/admin/settings', [
            'site_name' => 'Pisheyar Hub', 'org_name' => 'Pisheyar', 'repo_url' => 'https://github.com/TheServat/pardeh', 'captcha_level' => 'hard', 'social' => '[{"label":"X","url":"https://x.com/oly"}]',
            'signup_enabled' => '1', 'captcha_signup' => '1', 'platform_windows' => '1',
        ])->assertSessionHasNoErrors();
        $this->assertSame('Pisheyar Hub', Settings::get('site.name'));
        $this->assertFalse(Settings::get('releases.platforms')['linux']);
        $this->assertGreaterThan(0, DB::table('audit_log')->where('action', 'setting.update')->count());
        $this->post('/admin/settings', ['site_name' => 'x', 'org_name' => 'x', 'repo_url' => 'http://insecure.test', 'captcha_level' => 'easy'])->assertSessionHasErrors('repo_url');
    }

    public function test_cms_editor_saves_a_draft_and_publishes(): void
    {
        $this->actingAs($this->admin())->withSession($this->passed());
        $json = json_decode(json_encode(Cms::defaults('en')), true);
        $json['h1a'] = 'Fresh headline';
        $this->post('/admin/cms/en/save', ['content' => json_encode($json)])->assertSessionHasNoErrors();
        $this->get('/admin/cms/en/preview')->assertSee('Fresh headline');
        $this->post('/admin/cms/en/save', ['content' => '{not json'])->assertSessionHasErrors('content');
        $this->post('/admin/cms/en/publish')->assertSessionHasNoErrors();
        $this->get('/en/')->assertSee('Fresh headline');
    }

    public function test_banning_revokes_tokens_and_admins_cannot_be_banned(): void
    {
        $admin = $this->admin();
        $victim = User::factory()->create();
        $victim->createToken('app');
        $this->actingAs($admin)->withSession($this->passed())->post('/admin/users/'.$victim->id.'/ban', ['ban' => 1])->assertSessionHasNoErrors();
        $this->assertTrue($victim->fresh()->isBanned());
        $this->assertSame(0, $victim->tokens()->count());
        $this->post('/admin/users/'.$admin->id.'/ban', ['ban' => 1])->assertForbidden();
    }

    public function test_signup_login_and_captcha_fail_closed(): void
    {
        $this->post('/register', ['name' => 'Ada', 'email' => 'ada@example.test', 'password' => 'long enough pass', 'password_confirmation' => 'long enough pass'])->assertRedirect(route('verification.notice'));
        $this->assertAuthenticated();
        $this->post('/logout');
        $this->post('/login', ['email' => 'ada@example.test', 'password' => 'bad'])->assertSessionHasErrors('email');
        $this->post('/login', ['email' => 'ada@example.test', 'password' => 'long enough pass'])->assertRedirect();

        $this->post('/logout');
        Settings::set('captcha.signup', true);
        $payload = ['name' => 'Bob', 'email' => 'bob@example.test', 'password' => 'long enough pass', 'password_confirmation' => 'long enough pass'];
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha(false));          // Kelid unavailable
        $this->post('/register', $payload + ['kelid_token' => 'valid'])->assertSessionHasErrors('captcha');
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $this->post('/register', $payload + ['kelid_token' => 'nope'])->assertSessionHasErrors('captcha');
        $this->post('/register', $payload + ['kelid_token' => 'valid'])->assertRedirect(route('verification.notice'));
        $this->assertDatabaseHas('users', ['email' => 'bob@example.test']);
        $this->get('/kelid/challenge?action=signup')->assertOk();
        $this->get('/kelid/challenge?action=bogus')->assertStatus(422);
    }

    public function test_closed_signup_and_login_throttle(): void
    {
        Settings::set('signup.enabled', false);
        $this->get('/register')->assertForbidden();
        Settings::set('signup.enabled', true);
        for ($i = 0; $i < 5; $i++) {
            $this->post('/login', ['email' => 'x@example.test', 'password' => 'bad']);
        }
        $this->post('/login', ['email' => 'x@example.test', 'password' => 'bad'])->assertSessionHasErrors('email');
    }
}
