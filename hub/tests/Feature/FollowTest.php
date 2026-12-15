<?php

namespace Tests\Feature;

use App\Models\User;
use App\Social\Counters;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Laravel\Sanctum\Sanctum;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

class FollowTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    private function user(string $username, ?string $name = null): User
    {
        return User::factory()->create(['username' => $username, 'username_key' => \App\Domain\Profile\Username::key($username)] + ($name === null ? [] : ['name' => $name]));
    }

    private function follow(User $by, User $target, ?string $at = null): void
    {
        DB::table('social_follows')->insert(['follower_id' => $by->id, 'followee_id' => $target->id, 'created_at' => $at ?? now()]);
    }

    public function test_follow_and_unfollow_are_idempotent_and_keep_exact_counters(): void
    {
        $a = $this->user('alice_a');
        $b = $this->user('Bob.Builder');
        Sanctum::actingAs($a);

        $this->postJson('/api/v1/users/bob_builder/follow')->assertOk()->assertJson(['is_following' => true, 'followers' => 1]);   // case, dots and underscores do not matter
        $this->postJson('/api/v1/users/Bob.Builder/follow')->assertOk()->assertJson(['is_following' => true, 'followers' => 1]);        // retry or double tap
        $this->assertSame(1, Counters::many('profile', [$a->id])[$a->id]['following']);
        $this->assertSame(1, DB::table('social_notifications')->where(['user_id' => $b->id, 'type' => 'follow'])->count());

        $this->deleteJson('/api/v1/users/Bob.Builder/follow')->assertOk()->assertJson(['is_following' => false, 'followers' => 0]);
        $this->deleteJson('/api/v1/users/Bob.Builder/follow')->assertOk()->assertJson(['is_following' => false, 'followers' => 0]);
        $this->assertSame(0, Counters::many('profile', [$a->id])[$a->id]['following']);
    }

    public function test_follow_rules(): void
    {
        $a = $this->user('alice_a');
        $b = $this->user('bobby_b');
        $this->postJson('/api/v1/users/bobby_b/follow')->assertUnauthorized();
        Sanctum::actingAs($a);
        $this->postJson('/api/v1/users/alice_a/follow')->assertForbidden();      // not yourself
        $this->postJson('/api/v1/users/nobody_here/follow')->assertNotFound();
        $b->forceFill(['banned_at' => now()])->save();
        $this->postJson('/api/v1/users/bobby_b/follow')->assertNotFound();       // a banned member does not exist for this API
        $b->forceFill(['banned_at' => null])->save();
        DB::table('hidden_profiles')->insert(['user_id' => $b->id, 'hidden_at' => now()]);
        $this->postJson('/api/v1/users/bobby_b/follow')->assertNotFound();       // nor a hidden profile
        $this->getJson('/api/v1/users/bobby_b/followers')->assertNotFound();
    }

    public function test_lists_use_cursors_carry_is_following_and_drop_banned_and_hidden_members(): void
    {
        $target = $this->user('target_t');
        $viewer = $this->user('viewer_v');
        $fans = [];
        foreach (range(1, 5) as $i) {
            $fans[$i] = $this->user('fan_number'.$i);
            $this->follow($fans[$i], $target, now()->subMinutes(10 - $i)->toDateTimeString());   // fan 5 is the newest
        }
        $this->follow($viewer, $fans[4]);
        Sanctum::actingAs($viewer);

        $first = $this->getJson('/api/v1/users/target_t/followers?limit=2')->assertOk();
        $this->assertSame(['fan_number5', 'fan_number4'], array_column($first->json('items'), 'username'));
        $this->assertTrue($first->json('items.1.is_following'));
        $this->assertFalse($first->json('items.0.is_following'));
        $this->assertNotNull($first->json('next'));
        $second = $this->getJson('/api/v1/users/target_t/followers?limit=2&cursor='.$first->json('next'))->assertOk();
        $this->assertSame(['fan_number3', 'fan_number2'], array_column($second->json('items'), 'username'));
        // A new follow between two page loads neither repeats nor skips an older row (keyset, not offset).
        $late = $this->user('late_comer');
        $this->follow($late, $target);
        $third = $this->getJson('/api/v1/users/target_t/followers?limit=2&cursor='.$second->json('next'))->assertOk();
        $this->assertSame(['fan_number1'], array_column($third->json('items'), 'username'));
        $this->assertNull($third->json('next'));

        $fans[5]->forceFill(['banned_at' => now()])->save();
        DB::table('hidden_profiles')->insert(['user_id' => $fans[3]->id, 'hidden_at' => now()]);
        $names = array_column($this->getJson('/api/v1/users/target_t/followers?limit=50')->json('items'), 'username');
        $this->assertNotContains('fan_number5', $names);
        $this->assertNotContains('fan_number3', $names);
        $this->assertContains('fan_number4', $names);

        $this->getJson('/api/v1/users/viewer_v/following')->assertOk()->assertJsonPath('items.0.username', 'fan_number4')->assertJsonPath('items.0.is_following', true);
        $this->getJson('/api/v1/users/target_t/followers?cursor=garbage')->assertOk();   // an unknown cursor starts at the top
    }

    public function test_following_feed_tab_and_user_objects(): void
    {
        $viewer = $this->user('viewer_v');
        $writer = $this->user('writer_w');
        $other = $this->user('other_o');
        $this->hubVideo('aaaaaaaaaaa', ['en'], $writer->id);
        $this->hubVideo('bbbbbbbbbbb', ['en'], $other->id);
        $this->follow($viewer, $writer);
        Sanctum::actingAs($viewer);

        $res = $this->getJson('/api/v1/me/feed?tab=following')->assertOk();
        $this->assertCount(1, $res->json('items'));
        $this->assertSame('writer_w', $res->json('items.0.author.username'));
        $this->assertTrue($res->json('items.0.author.is_following'));
        $this->assertStringStartsWith('http', $res->json('items.0.author.avatar'));
        $latest = $this->getJson('/api/v1/me/feed?tab=latest')->assertOk();
        $this->assertCount(2, $latest->json('items'));
        $flags = collect($latest->json('items'))->mapWithKeys(fn ($i) => [$i['author']['username'] => $i['author']['is_following']])->all();
        ksort($flags);
        $this->assertSame(['other_o' => false, 'writer_w' => true], $flags);
        $this->getJson('/api/v1/me/feed?tab=nonsense')->assertUnprocessable();
        $this->getJson('/api/v1/me/feed?tab=top')->assertOk();
        $this->getJson('/api/v1/me/feed?tab=foryou')->assertOk();
    }

    public function test_profile_and_list_pages(): void
    {
        $target = $this->user('target_t', 'Real Name');
        $fan = $this->user('fan_one', 'Fan Real');
        $this->follow($fan, $target);
        DB::table('social_counters')->insert(['subject_type' => 'profile', 'subject_id' => $target->id, 'followers' => 1]);

        $this->get('/community/u/Target.T')->assertOk()->assertSee('target_t')->assertDontSee('Real Name')->assertSee('/community/u/target_t/followers', false);
        $this->get('/community/u/'.$target->id)->assertOk();
        $this->get('/community/u/target_t/followers')->assertOk()->assertSee('fan_one')->assertDontSee('Fan Real');
        $this->get('/community/u/target_t/following')->assertOk()->assertDontSee('fan_one');
        $this->get('/en/community/u/fan_one/following')->assertOk()->assertSee('target_t');
        $this->get('/community/u/unknown_person/followers')->assertNotFound();
        $this->actingAs(User::factory()->create())->get('/community/u/target_t/followers')->assertOk()->assertSee('/community/follow', false);
        $fan->forceFill(['banned_at' => now()])->save();
        $this->get('/community/u/target_t/followers')->assertOk()->assertDontSee('fan_one');
        $this->get('/community/u/fan_one')->assertNotFound();
    }
}
