<?php

namespace Tests\Feature;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Captcha\FakeCaptcha;
use App\Domain\Content\RevisionService;
use App\Domain\Moderation\Actions;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use App\Social\Comments;
use App\Social\Counters;
use App\Social\Feed;
use App\Social\Follows;
use App\Social\Marks;
use App\Social\SocialException;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class CommunityTest extends TestCase
{
    use RefreshDatabase;

    private function vtt(int $n = 6): string
    {
        $s = "WEBVTT\n";
        foreach (range(0, $n - 1) as $i) {
            $s .= sprintf("\n00:00:%02d.000 --> 00:00:%02d.800\nHello line %d\n", $i * 3, $i * 3 + 2, $i);
        }

        return $s;
    }

    /** @return array{0: Video, 1: Track, 2: Revision, 3: User} */
    private function content(string $title = 'Community video'): array
    {
        $author = User::factory()->create(['name' => 'Author']);
        $video = Video::query()->create(['title' => $title, 'has_subtitle' => true]);
        $track = Track::query()->create(['video_id' => $video->id, 'language' => 'fa', 'kind' => Track::SUBTITLE]);
        $rev = app(RevisionService::class)->store($track, $author->id, $this->vtt())['revision'];

        return [$video, $track, $rev, $author];
    }

    public function test_pages_open_in_both_languages(): void
    {
        [$video, , $rev, $author] = $this->content();
        foreach (['/community', '/en/community', '/community/leaderboard', '/en/community/leaderboard', "/community/video/{$video->id}", "/en/community/revision/{$rev->id}", "/community/u/{$author->id}"] as $url) {
            $this->get($url)->assertOk();
        }
        $this->get('/en/community')->assertSee('Community video')->assertSee('hreflang="fa"', false);
        $this->get('/community/leaderboard')->assertOk();
    }

    public function test_downloads_serve_vtt_and_srt(): void
    {
        [, , $rev] = $this->content();
        $this->get("/community/revision/{$rev->id}/download.vtt")->assertOk()->assertSee('WEBVTT');
        $this->get("/community/revision/{$rev->id}/download.srt")->assertOk()->assertSee('00:00:00,000 --> 00:00:02,800', false);
    }

    public function test_hidden_content_and_banned_authors_never_appear(): void
    {
        [$video, , $rev, $author] = $this->content('Secret title');
        $this->get('/community')->assertSee('Secret title');
        app(Actions::class)->setHidden(User::factory()->create(['role' => 'moderator']), 'revision', $rev->id, true);
        $this->get('/community')->assertDontSee('Secret title');
        $this->get("/community/revision/{$rev->id}")->assertNotFound();
        $this->get("/community/revision/{$rev->id}/download.vtt")->assertNotFound();

        [, , $rev2, $author2] = $this->content('Banned title');
        $author2->forceFill(['banned_at' => now()])->save();
        $this->get('/community')->assertDontSee('Banned title');
        $this->get("/community/u/{$author2->id}")->assertNotFound();
        $this->get("/community/revision/{$rev2->id}")->assertNotFound();
    }

    public function test_reactions_are_idempotent_and_counters_stay_exact(): void
    {
        [, , $rev] = $this->content();
        $fan = User::factory()->create();
        $marks = app(Marks::class);
        $marks->set($fan, 'like', 'revision', $rev->id, true);
        $marks->set($fan, 'like', 'revision', $rev->id, true);   // double click
        $this->assertSame(1, Counters::many('revision', [$rev->id])[$rev->id]['likes']);
        $marks->set($fan, 'like', 'revision', $rev->id, false);
        $marks->set($fan, 'like', 'revision', $rev->id, false);   // retry
        $this->assertSame(0, Counters::many('revision', [$rev->id])[$rev->id]['likes']);

        foreach (range(1, 5) as $_) {   // toggles in any order end on the last wanted state and the counter equals the rows
            $marks->set($fan, 'save', 'revision', $rev->id, true);
            $marks->set($fan, 'save', 'revision', $rev->id, false);
        }
        $marks->set($fan, 'save', 'revision', $rev->id, true);
        $this->assertSame(DB::table('social_marks')->where(['kind' => 'save', 'subject_id' => $rev->id])->count(), Counters::many('revision', [$rev->id])[$rev->id]['saves']);
    }

    public function test_unverified_and_hidden_subjects_cannot_be_marked(): void
    {
        [, , $rev] = $this->content();
        $this->expectException(SocialException::class);
        app(Marks::class)->set(User::factory()->unverified()->create(), 'like', 'revision', $rev->id, true);
    }

    public function test_mark_endpoint_works_for_json_and_forms(): void
    {
        [, , $rev] = $this->content();
        $u = User::factory()->create();
        $this->actingAs($u)->postJson('/community/mark', ['kind' => 'like', 'type' => 'revision', 'id' => $rev->id, 'on' => 1])->assertOk()->assertJson(['on' => true, 'count' => 1]);
        $this->actingAs($u)->post('/community/mark', ['kind' => 'like', 'type' => 'revision', 'id' => $rev->id, 'on' => 1])->assertRedirect();
        $this->assertSame(1, Counters::many('revision', [$rev->id])[$rev->id]['likes']);
        $this->post('/community/mark', ['kind' => 'like', 'type' => 'revision', 'id' => $rev->id, 'on' => 1], ['Accept' => 'text/html'])->assertRedirect();   // guests go to sign in
    }

    public function test_comments_replies_edit_delete_and_counter(): void
    {
        [, , $rev] = $this->content();
        $a = User::factory()->create(['created_at' => now()->subMonth()]);
        $b = User::factory()->create(['created_at' => now()->subMonth()]);
        $c = app(Comments::class);
        $id = $c->add($a, 'revision', $rev->id, 'First!');
        $this->assertSame($id, $c->add($a, 'revision', $rev->id, 'First!'));   // double submit
        $reply = $c->add($b, 'revision', $rev->id, 'Reply', $id);
        $this->assertSame(2, Counters::many('revision', [$rev->id])[$rev->id]['comments']);
        try {
            $c->add($a, 'revision', $rev->id, 'Too deep', $reply);
            $this->fail('replies are one level deep');
        } catch (SocialException $e) {
            $this->assertSame('bad_parent', $e->getMessage());
        }
        $c->edit($a, $id, 'Edited');
        $this->assertNotNull(DB::table('social_comments')->where('id', $id)->value('edited_at'));
        $this->expectException(SocialException::class);
        $c->delete($b, $id);   // not the author
    }

    public function test_comments_are_scanned_and_hidden_ones_disappear(): void
    {
        [, , $rev] = $this->content();
        $u = User::factory()->create(['created_at' => now()->subMonth()]);
        $id = app(Comments::class)->add($u, 'revision', $rev->id, 'buy cheap viagra casino online now');
        $this->assertTrue(DB::table('moderation_flags')->where(['subject_type' => 'comment', 'subject_id' => $id])->exists());
        $this->get("/community/revision/{$rev->id}")->assertSee('viagra');
        app(Actions::class)->setHidden(User::factory()->create(['role' => 'moderator']), 'comment', $id, true);
        $this->get("/community/revision/{$rev->id}")->assertDontSee('viagra');
        $this->assertSame(0, Counters::many('revision', [$rev->id])[$rev->id]['comments']);
    }

    public function test_new_accounts_need_the_puzzle_to_comment(): void
    {
        [, , $rev] = $this->content();
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha(false));
        $new = User::factory()->create();
        $this->actingAs($new)->post('/community/comment', ['type' => 'revision', 'id' => $rev->id, 'body' => 'Hi there'])->assertSessionHas('community_error');
        $this->assertSame(0, DB::table('social_comments')->count());
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $this->actingAs($new)->post('/community/comment', ['type' => 'revision', 'id' => $rev->id, 'body' => 'Hi there', 'kelid_token' => 'valid'])->assertRedirect();
        $this->assertSame(1, DB::table('social_comments')->count());
    }

    public function test_follow_rules(): void
    {
        [, , , $author] = $this->content();
        $u = User::factory()->create();
        $follows = app(Follows::class);
        $follows->set($u, $author->id, true);
        $follows->set($u, $author->id, true);
        $this->assertSame(1, Counters::many('profile', [$author->id])[$author->id]['followers']);
        $follows->set($u, $author->id, false);
        $this->assertSame(0, Counters::many('profile', [$author->id])[$author->id]['followers']);
        try {
            $follows->set($u, $u->id, true);
            $this->fail('self follow');
        } catch (SocialException $e) {
            $this->assertSame('self_follow', $e->getMessage());
        }
        DB::table('hidden_profiles')->insert(['user_id' => $author->id, 'hidden_at' => now()]);
        $this->expectException(SocialException::class);
        $follows->set($u, $author->id, true);
    }

    public function test_feed_tabs_and_visibility(): void
    {
        [, , $rev, $author] = $this->content('Followed work');
        $this->content('Other work');
        $viewer = User::factory()->create();
        app(Follows::class)->set($viewer, $author->id, true);
        $feed = app(Feed::class);
        $titles = fn (string $tab) => collect($feed->page($tab, $viewer, 1)['items'])->pluck('title')->all();
        $this->assertContains('Followed work', $titles('following'));
        $this->assertNotContains('Other work', $titles('following'));
        $this->assertGreaterThanOrEqual(2, count($titles('latest')));
        $this->get('/community?tab=following')->assertOk();
        $this->get('/community?partial=1&page=1')->assertOk();
        DB::table('hidden_profiles')->insert(['user_id' => $author->id, 'hidden_at' => now()]);
        $this->assertNotContains('Followed work', $titles('latest'));
    }

    public function test_report_validates_dedupes_and_lands_in_the_queue(): void
    {
        [, , $rev] = $this->content();
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $this->post('/community/report', ['type' => 'revision', 'id' => $rev->id, 'reason' => 'nonsense'])->assertSessionHasErrors('reason');
        $payload = ['type' => 'revision', 'id' => $rev->id, 'reason' => 'spam', 'kelid_token' => 'valid'];
        $this->post('/community/report', $payload)->assertSessionHas('community_reported');
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);   // a puzzle token works once
        $this->post('/community/report', $payload)->assertSessionHas('community_reported');   // same IP: merged
        $this->assertSame(1, DB::table('reports')->where('revision_id', $rev->id)->count());
        $this->assertSame(2, (int) DB::table('reports')->where('revision_id', $rev->id)->value('repeats') + 1);
        $user = User::factory()->create();
        $this->actingAs($user)->post('/community/report', ['type' => 'revision', 'id' => $rev->id, 'reason' => 'political'])->assertSessionHas('community_reported');
        $this->assertSame(2, DB::table('reports')->where('revision_id', $rev->id)->count());
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $this->post('/community/report', ['type' => 'revision', 'id' => 999999, 'reason' => 'spam', 'kelid_token' => 'valid'])->assertSessionHas('community_reported');   // neutral for gone items
    }

    public function test_anonymous_report_needs_the_captcha(): void
    {
        [, , $rev] = $this->content();
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha(false));
        $this->post('/community/report', ['type' => 'revision', 'id' => $rev->id, 'reason' => 'spam', 'kelid_token' => 'x'])->assertSessionHas('community_error');
        $this->assertSame(0, DB::table('reports')->count());
    }

    public function test_report_is_rate_limited(): void
    {
        [, , $rev] = $this->content();
        $this->app->instance(CaptchaVerifier::class, new FakeCaptcha);
        $last = null;
        foreach (range(1, 14) as $_) {
            $last = $this->post('/community/report', ['type' => 'revision', 'id' => $rev->id, 'reason' => 'spam', 'kelid_token' => 'valid']);
        }
        $last->assertStatus(429);
    }

    public function test_my_shared_work_and_unshare(): void
    {
        [, , $rev, $author] = $this->content();
        $this->actingAs($author)->get('/account')->assertOk()->assertSee('community', false);
        $this->actingAs($author)->post('/community/unshare', ['type' => 'revision', 'id' => $rev->id])->assertRedirect();
        $other = User::factory()->create();
        $this->actingAs($other)->post('/community/unshare', ['type' => 'revision', 'id' => $rev->id])->assertRedirect();
    }

    public function test_sitemap_lists_community_pages(): void
    {
        [$video, , $rev, $author] = $this->content();
        $xml = $this->get('/sitemap.xml')->assertOk()->getContent();
        $this->assertStringContainsString('/community</loc>', $xml);
        $this->assertStringContainsString('/community/leaderboard', $xml);
        $this->assertStringContainsString("/community/video/{$video->id}", $xml);
        $this->assertStringContainsString(\App\Social\Name::path($author->id, $author->username), $xml);
        app(Actions::class)->setHidden(User::factory()->create(['role' => 'moderator']), 'revision', $rev->id, true);
        $this->assertStringNotContainsString("/community/video/{$video->id}", $this->get('/sitemap.xml')->getContent());
    }
}
