<?php

namespace Tests\Feature;

use App\Domain\Profile\AvatarPresets;
use App\Domain\Profile\AvatarService;
use App\Domain\Profile\ImageScreen;
use App\Domain\Profile\TermScreen;
use App\Domain\Profile\Username;
use App\Domain\Profile\UsernameService;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\UploadedFile;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

/** Usernames (rules, uniqueness, reservation, cooldown, forced picker, API error) and avatars (presets, uploads, moderation). */
class ProfileTest extends TestCase
{
    use RefreshDatabase;

    /** @return array<string, array{string, bool}> */
    public static function names(): array
    {
        return [
            'plain' => ['alice', true], 'with digits' => ['alice99', true], 'dot and underscore' => ['al.ice_9', true], 'min length' => ['abc', true],
            'max length' => [str_repeat('a', 20), true], 'too short' => ['ab', false], 'too long' => [str_repeat('a', 21), false],
            'starts with digit' => ['9alice', false], 'starts with underscore' => ['_alice', false], 'double dot' => ['al..ice', false], 'double underscore' => ['al__ice', false],
            'dot then underscore' => ['al._ice', false], 'space' => ['al ice', false], 'persian' => ['علی', false], 'dash' => ['al-ice', false], 'emoji' => ['alice😀', false],
            'empty' => ['', false],
        ];
    }

    #[DataProvider('names')]
    public function test_shape_rules(string $name, bool $valid): void
    {
        $this->assertSame($valid, Username::valid($name));
    }

    public function test_key_is_case_insensitive_and_collapses_lookalikes_and_separators(): void
    {
        $this->assertSame(Username::key('John_Doe'), Username::key('john.doe'));
        $this->assertSame(Username::key('sajjad'), Username::key('s.ajjad'));
        $this->assertSame(Username::key('sajjad'), Username::key('Sa.jja.d'));
        $this->assertSame(Username::key('sajjad'), Username::key('sa_jjad'));
        $this->assertSame(Username::key('j0hndoe'), Username::key('JohnDoe'));
        $this->assertSame(Username::key('Mila'), Username::key('M1la'));
        $this->assertSame(Username::key('Mila'), Username::key('MiIa'));   // i and I and l and 1 are one letter
        $this->assertNotSame(Username::key('alice'), Username::key('alicia'));
    }

    public function test_reserved_names_include_lookalikes_and_route_names(): void
    {
        foreach (['admin', 'Admin', 'adm1n', 'ADM.IN', 'oly', '0ly', 'support', 'moderator', 'root', 'api', 'www', 'help', 'system', 'official', 'team', 'login', 'account', 'device', 'download'] as $n) {
            $this->assertTrue(Username::reserved($n), $n);
        }
        $this->assertFalse(Username::reserved('alice'));
        $svc = app(UsernameService::class);
        $this->assertSame('reserved', $svc->problem('Admin', null));
    }

    public function test_offensive_terms_are_screened_through_the_port(): void
    {
        config(['hub.profile.blocked_terms' => ['badword']]);
        $svc = app(UsernameService::class);
        $this->assertSame('blocked', $svc->problem('xBadWordx', null));
        $this->assertSame('blocked', $svc->problem('bad.w0rd', null));       // lookalikes and separators do not get around it
        $this->assertNull($svc->problem('goodname', null));
        $this->app->instance(TermScreen::class, new class implements TermScreen
        {
            public function blocks(string $text): bool
            {
                return str_contains(strtolower($text), 'nope');
            }
        });
        $this->assertSame('blocked', app(UsernameService::class)->problem('nope1', null));
    }

    // ---- uniqueness and the race ----

    public function test_a_taken_name_is_refused_in_any_spelling(): void
    {
        $a = User::factory()->create(['username' => 'John_Doe']);
        $b = User::factory()->create(['username' => 'bob']);
        $svc = app(UsernameService::class);
        $this->assertSame('taken', $svc->set($b, 'john.doe'));
        $this->assertSame('taken', $svc->set($b, 'J0hnD0e'));
        $this->assertSame('bob', $b->fresh()->username);
        $this->assertSame('John_Doe', $a->fresh()->username, 'stored as typed');
    }

    public function test_two_people_picking_the_same_name_at_once_one_wins_and_the_other_gets_a_clear_answer(): void
    {
        $a = User::factory()->create(['username' => null]);
        $b = User::factory()->create(['username' => null]);
        // Both pass the availability check (the race window); only the unique index on username_key can decide.
        $blind = new class(app(TermScreen::class)) extends UsernameService
        {
            public function problem(string $name, ?User $user): ?string
            {
                return null;
            }
        };
        $this->assertNull($blind->set($a, 'Sunny'));
        $this->assertSame('taken', $blind->set($b, 'sunny'));
        $this->assertSame(1, User::query()->where('username_key', Username::key('Sunny'))->count());
        $this->assertNull($b->fresh()->username);
    }

    public function test_cooldown_and_reservation_of_the_old_name(): void
    {
        $a = User::factory()->create(['username' => null]);
        $b = User::factory()->create(['username' => null]);
        $svc = app(UsernameService::class);
        $this->assertNull($svc->set($a, 'alice'));                          // the first choice does not start the cooldown
        $this->assertNull($svc->set($a, 'alicia'));
        $this->assertNotNull($a->fresh()->username_changed_at);
        $this->assertSame('cooldown', $svc->set($a, 'alisa'));              // only one change per 30 days
        $this->assertNull($svc->set($a, 'ALICIA'));                         // a pure case change of your own name is free
        $this->assertSame('ALICIA', $a->fresh()->username);
        $this->assertSame('taken', $svc->set($b, 'alice'), 'the old name is reserved');
        $this->travel(31)->days();
        UsernameService::prune();
        $this->assertNull($svc->set($b, 'alice'));
        $this->assertNull($svc->set($a->fresh(), 'alisa'));
        $this->assertDatabaseHas('audit_log', ['action' => 'user.username_set']);
        $this->assertDatabaseHas('audit_log', ['action' => 'user.username_changed']);
    }

    public function test_availability_endpoint_answers_about_usernames_only_and_is_rate_limited(): void
    {
        User::factory()->create(['username' => 'taken_one']);
        $me = User::factory()->create(['username' => null, 'email' => 'secret@example.test', 'phone' => '+989121234567']);
        $this->getJson('/account/profile/username-check?name=free_name')->assertUnauthorized();
        $this->actingAs($me);
        $this->getJson('/account/profile/username-check?name=free_name')->assertOk()->assertExactJson(['available' => true, 'reason' => null]);
        $this->getJson('/account/profile/username-check?name=Taken.One')->assertExactJson(['available' => false, 'reason' => 'taken']);
        $this->getJson('/account/profile/username-check?name=admin')->assertExactJson(['available' => false, 'reason' => 'reserved']);
        $this->getJson('/account/profile/username-check?name=secret@example.test')->assertExactJson(['available' => false, 'reason' => 'invalid']);   // never an email lookup
        for ($i = 0; $i < 40; $i++) {
            $this->getJson('/account/profile/username-check?name=n'.$i.'abc');
        }
        $this->getJson('/account/profile/username-check?name=zzz')->assertStatus(429);
    }

    // ---- forced picker ----

    public function test_a_signed_in_user_without_a_username_is_sent_to_the_picker_and_returns_to_where_they_were_going(): void
    {
        $u = User::factory()->create(['username' => null]);
        $this->actingAs($u);
        $this->get('/account')->assertRedirect('/account/profile');
        $this->get('/device?code=ABCD-EFGH')->assertRedirect('/account/profile');
        $this->get('/account/profile')->assertOk()->assertSee('data-check-url', false);
        $this->post('/account/profile/username', ['username' => 'admin'])->assertSessionHasErrors('username');
        $this->post('/account/profile/username', ['username' => 'sara_1'])->assertRedirect(url('/device?code=ABCD-EFGH'));
        $this->assertSame('sara_1', $u->fresh()->username);
        $this->get('/account')->assertOk()->assertSee('@sara_1');
    }

    public function test_existing_accounts_with_a_password_are_sent_to_the_picker_at_next_sign_in(): void
    {
        $u = User::factory()->create(['username' => null, 'email' => 'old@example.test', 'password' => 'long enough pass']);
        $this->post('/login', ['email' => 'old@example.test', 'password' => 'long enough pass'])->assertRedirect();
        $this->get('/account')->assertRedirect('/account/profile');
        $this->assertNotNull($u);
    }

    public function test_api_clients_get_a_clear_error_until_a_username_is_set(): void
    {
        $u = User::factory()->create(['username' => null]);
        $token = $u->createToken('app')->plainTextToken;
        $h = ['Authorization' => 'Bearer '.$token];
        $this->getJson('/api/v1/me', $h)->assertOk()->assertJsonPath('username', null)->assertJsonStructure(['avatar_url']);
        $this->postJson('/api/v1/uploads', [], $h)->assertForbidden()->assertJsonPath('error', 'username_required')->assertJsonPath('profile_url', url('/account/profile'));
        $this->getJson('/api/v1/me/devices', $h)->assertOk();                  // the profile area stays reachable
        $this->putJson('/api/v1/me/username', ['username' => 'a'], $h)->assertStatus(422)->assertJsonPath('error', 'username_invalid');
        $this->putJson('/api/v1/me/username', ['username' => 'oly'], $h)->assertStatus(422)->assertJsonPath('error', 'username_reserved');
        $this->putJson('/api/v1/me/username', ['username' => 'sara_api'], $h)->assertOk()->assertJsonPath('username', 'sara_api');
        $this->postJson('/api/v1/uploads', [], $h)->assertStatus(400);          // past the username gate (the body itself is invalid)
    }

    // ---- avatars ----

    public function test_default_is_generated_initials_and_presets_render_with_the_chosen_colour(): void
    {
        $u = User::factory()->create(['username' => 'sara_x', 'name' => 'Sara Test']);
        $r = $this->get('/avatars/'.$u->id)->assertOk();
        $this->assertSame('image/svg+xml', $r->headers->get('Content-Type'));
        $this->assertStringContainsString('>SX<', $r->getContent());
        $this->assertStringContainsString('immutable', (string) $r->headers->get('Cache-Control'));
        $this->assertCount(32, AvatarPresets::ids());

        $this->actingAs($u);
        $this->post('/account/profile/avatar/preset', ['preset' => 'a07', 'bg' => '#2ec4a6'])->assertSessionHasNoErrors();
        $svg = $this->get('/avatars/'.$u->id)->getContent();
        $this->assertStringContainsString('fill="#2ec4a6"', $svg);
        $this->post('/account/profile/avatar/preset', ['preset' => 'a99', 'bg' => '#2ec4a6'])->assertSessionHasErrors('avatar');
        $this->post('/account/profile/avatar/preset', ['preset' => 'a07', 'bg' => '#123456'])->assertSessionHasErrors('avatar');
        $this->get('/avatars/preset/a32?bg=%23ff6b8a')->assertOk();
        $this->get('/avatars/preset/a33')->assertNotFound();
        foreach (AvatarPresets::ids() as $id) {                                  // every composition is well-formed XML
            $this->assertNotFalse(simplexml_load_string(AvatarPresets::svg($id, AvatarPresets::COLORS[0])), $id);
        }
    }

    /** @return string PNG bytes of a w x h picture */
    private function png(int $w, int $h, bool $palette = false): string
    {
        $im = $palette ? imagecreate($w, $h) : imagecreatetruecolor($w, $h);
        imagecolorallocate($im, 200, 40, 90);
        ob_start();
        imagepng($im);

        return (string) ob_get_clean();
    }

    private function upload(string $bytes, string $name = 'me.png')
    {
        return $this->post('/account/profile/avatar/upload', ['image' => UploadedFile::fake()->createWithContent($name, $bytes)]);
    }

    public function test_an_upload_is_reencoded_to_a_256_webp_with_a_random_name_and_served_cached(): void
    {
        Storage::fake('local');
        $u = User::factory()->create(['username' => 'pic_user']);
        $this->actingAs($u);
        $this->upload($this->png(600, 300))->assertSessionHasNoErrors();
        $u->refresh();
        $this->assertSame('upload', $u->avatar_kind);
        $this->assertSame('approved', $u->avatar_status);
        $this->assertMatchesRegularExpression('/^[a-f0-9]{32}\.webp$/', (string) $u->avatar_file);
        Storage::disk('local')->assertExists('avatars/'.$u->avatar_file);
        $r = $this->get('/avatars/'.$u->id)->assertOk();
        $this->assertSame('image/webp', $r->headers->get('Content-Type'));
        $this->assertStringContainsString('max-age=31536000', (string) $r->headers->get('Cache-Control'));
        $info = getimagesizefromstring($r->getContent());
        $this->assertSame([256, 256, IMAGETYPE_WEBP], [$info[0], $info[1], $info[2]]);
        // Replacing it removes the old file; resetting goes back to initials.
        $old = $u->avatar_file;
        $this->upload($this->png(300, 600))->assertSessionHasNoErrors();
        Storage::disk('local')->assertMissing('avatars/'.$old);
        $this->post('/account/profile/avatar/reset');
        $this->assertCount(0, Storage::disk('local')->allFiles('avatars'));
        $this->assertStringContainsString('<svg', $this->get('/avatars/'.$u->id)->getContent());
    }

    public function test_exif_and_other_metadata_are_stripped(): void
    {
        Storage::fake('local');
        $u = User::factory()->create(['username' => 'exif_user']);
        $this->actingAs($u);
        $im = imagecreatetruecolor(64, 64);
        ob_start();
        imagejpeg($im);
        $jpeg = (string) ob_get_clean();
        $payload = "Exif\0\0SECRET-GPS-47.1,8.5 comment";
        $jpeg = substr($jpeg, 0, 2)."\xFF\xE1".pack('n', strlen($payload) + 2).$payload.substr($jpeg, 2);   // an APP1 segment right after SOI
        $this->assertStringContainsString('SECRET-GPS', $jpeg);
        $this->upload($jpeg, 'photo.jpg')->assertSessionHasNoErrors();
        $stored = Storage::disk('local')->get('avatars/'.$u->fresh()->avatar_file);
        $this->assertStringNotContainsString('SECRET-GPS', $stored);
        $this->assertStringNotContainsString('Exif', $stored);
        $this->assertStringNotContainsString('EXIF', $stored);
    }

    public function test_fake_types_oversized_animated_and_bomb_uploads_are_refused(): void
    {
        Storage::fake('local');
        $u = User::factory()->create(['username' => 'bad_uploads']);
        $this->actingAs($u);
        $this->upload('<?php echo 1;', 'shell.png')->assertSessionHasErrors('avatar');                 // not an image at all, whatever the name
        $this->upload('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', 'x.png')->assertSessionHasErrors('avatar');
        $gif = base64_decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7');
        $this->upload($gif, 'cute.png')->assertSessionHasErrors('avatar');                               // a GIF renamed to png is still a GIF
        $this->post('/account/profile/avatar/upload', ['image' => UploadedFile::fake()->create('big.png', 3000, 'image/png')])->assertSessionHasErrors('image');
        $bomb = $this->png(4000, 4000, true);                                                            // tiny file, 16 million pixels
        $this->assertLessThan(200000, strlen($bomb));
        $this->upload($bomb)->assertSessionHasErrors('avatar');
        $png = $this->png(32, 32);
        $idat = strpos($png, 'IDAT') - 4;
        $actl = pack('N', 8).'acTL'.pack('N2', 2, 0).pack('N', 0);
        $this->upload(substr($png, 0, $idat).$actl.substr($png, $idat))->assertSessionHasErrors('avatar');   // animated PNG
        $this->assertNull($u->fresh()->avatar_kind);
        $this->assertCount(0, Storage::disk('local')->allFiles('avatars'));
    }

    public function test_a_pending_upload_is_visible_to_its_owner_only_until_approved(): void
    {
        Storage::fake('local');
        config(['hub.profile.avatar_policy' => 'manual']);
        $u = User::factory()->create(['username' => 'shy_user']);
        $other = User::factory()->create(['username' => 'other_one']);
        $mod = User::factory()->create(['role' => 'moderator', 'totp_confirmed_at' => now(), 'username' => 'the_mod']);
        $this->actingAs($u);
        $this->upload($this->png(100, 100))->assertSessionHas('profile_status');
        $this->assertSame('pending', $u->fresh()->avatar_status);
        $public = $this->get('/avatars/'.$u->id);
        $this->assertSame('image/svg+xml', $public->headers->get('Content-Type'), 'everybody else sees initials');
        $this->assertSame('image/webp', $this->get('/account/profile/avatar/preview')->headers->get('Content-Type'), 'the uploader sees the real image');
        $this->actingAs($other)->get('/account/profile/avatar/preview')->assertNotFound();

        $this->actingAs($mod)->withSession(['admin_2fa' => true, 'admin_confirmed_at' => time()]);
        $this->get('/admin/avatars')->assertOk()->assertSee('shy_user');
        $this->get('/admin/avatars/'.$u->id.'/image')->assertOk();
        $this->post('/admin/avatars/'.$u->id, ['action' => 'approve'])->assertSessionHasNoErrors();
        $this->assertSame('image/webp', $this->get('/avatars/'.$u->id)->headers->get('Content-Type'));
        $this->assertDatabaseHas('audit_log', ['action' => 'user.avatar_approved']);

        $this->actingAs($u->fresh());
        $this->upload($this->png(100, 100));
        $this->actingAs($mod)->post('/admin/avatars/'.$u->id, ['action' => 'reject']);
        $this->assertSame('rejected', $u->fresh()->avatar_status);
        $this->assertNull($u->fresh()->avatar_file);
        $this->assertCount(0, Storage::disk('local')->allFiles('avatars'));
    }

    public function test_an_image_screen_can_reject_outright(): void
    {
        Storage::fake('local');
        $this->app->instance(ImageScreen::class, new class implements ImageScreen
        {
            public function review(string $webp): string
            {
                return self::REJECTED;
            }
        });
        $u = User::factory()->create(['username' => 'rej_user']);
        $this->actingAs($u);
        $this->upload($this->png(100, 100))->assertSessionHasErrors('avatar');
        $this->assertCount(0, Storage::disk('local')->allFiles('avatars'));
        $this->assertNull(app(AvatarService::class)::path($u->fresh()));
    }

    public function test_deleting_the_account_removes_the_avatar_file_and_username(): void
    {
        Storage::fake('local');
        $u = User::factory()->create(['username' => 'bye_user', 'password' => 'long enough pass']);
        $this->actingAs($u);
        $this->upload($this->png(100, 100));
        $this->post('/account/delete', ['mode' => 'anonymise', 'password' => 'long enough pass'])->assertSessionHasNoErrors()->assertRedirect('/');
        $this->assertCount(0, Storage::disk('local')->allFiles('avatars'));
        $this->assertSame(0, DB::table('users')->where('username', 'bye_user')->count());
    }
}
