<?php

namespace Tests\Feature;

use App\Domain\Moderation\Actions;
use App\Jobs\ScanContent;
use App\Domain\Moderation\ReportService;
use App\Domain\Moderation\ReviewQueue;
use App\Domain\Moderation\Rules;
use App\Domain\Moderation\Scanner;
use App\Domain\Moderation\Subjects;
use App\Domain\Profile\TermScreen;
use App\Domain\Roadmaps\Progress;
use App\Domain\Roadmaps\RoadmapBuilder;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Domain\Roadmaps\RoadmapInvalid;
use App\Domain\Roadmaps\RoadmapModeration;
use App\Domain\Roadmaps\RoadmapPublished;
use App\Domain\Roadmaps\ScannerRoadmapModeration;
use App\Models\User;
use App\Social\Counters;
use App\Social\Leaderboard;
use App\Social\Points;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Queue;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

/** The three features working together: usernames in the community, roadmaps in the social module, the moderation scanner and the leaderboard. */
class IntegrationTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    private function term(string $term, int $weight): void
    {
        DB::table('moderation_terms')->insert(['category' => 'adult', 'lang' => 'en', 'term' => $term, 'weight' => $weight, 'enabled' => true, 'created_at' => now(), 'updated_at' => now()]);
        Rules::flush();
    }

    private function community(string $title = 'My roadmap'): array
    {
        $owner = $this->member(['name' => 'Real Owner', 'username' => 'owner_o', 'username_key' => \App\Domain\Profile\Username::key('owner_o')]);
        $id = $this->roadmap($title, '', by: $owner, official: false);

        return [$owner, $id, (string) DB::table('roadmaps')->where('id', $id)->value('slug')];
    }

    public function test_the_public_name_is_the_username_in_the_leaderboard_and_the_community(): void
    {
        [$owner, $id] = $this->community();
        $fan = $this->member();
        $this->actingAs($fan)->postJson('/community/mark', ['kind' => 'like', 'type' => 'roadmap', 'id' => $id, 'on' => 1])->assertOk();
        app(Leaderboard::class)->aggregateAll();

        $this->getJson('/api/v1/leaderboard?period=all')->assertOk()->assertJsonPath('items.0.name', 'owner_o')->assertJsonPath('items.0.username', 'owner_o');
        $this->get('/community/leaderboard')->assertOk()->assertSee('owner_o')->assertDontSee('Real Owner');
        $this->get('/community/u/owner_o')->assertOk()->assertSee('owner_o')->assertDontSee('Real Owner');
        $this->assertStringContainsString('/avatars/'.$owner->id.'?v=', $this->getJson('/api/v1/leaderboard?period=all')->json('items.0.avatar'));
    }

    public function test_roadmaps_take_likes_saves_and_comments_through_the_social_module(): void
    {
        [$owner, $id, $slug] = $this->community('Rustacean path');
        $fan = $this->member(['created_at' => now()->subDays(60)]);
        config(['social.new_account_days' => 0]);

        $this->actingAs($fan);
        $this->postJson('/community/mark', ['kind' => 'like', 'type' => 'roadmap', 'id' => $id, 'on' => 1])->assertOk()->assertJson(['on' => true, 'count' => 1]);
        $this->postJson('/community/mark', ['kind' => 'like', 'type' => 'roadmap', 'id' => $id, 'on' => 1])->assertOk()->assertJson(['count' => 1]);   // double click
        $this->postJson('/community/mark', ['kind' => 'save', 'type' => 'roadmap', 'id' => $id, 'on' => 1])->assertOk();
        $this->post('/community/comment', ['type' => 'roadmap', 'id' => $id, 'body' => 'Great path, thank you'])->assertRedirect();

        $this->assertSame(['likes' => 1, 'saves' => 1, 'comments' => 1, 'followers' => 0, 'following' => 0], Counters::many('roadmap', [$id])[$id]);
        $this->assertSame(1, DB::table('social_notifications')->where(['user_id' => $owner->id, 'type' => 'like', 'subject_type' => 'roadmap'])->count());
        $this->assertSame(2, DB::table('social_points')->where(['user_id' => $owner->id, 'grp' => 'roadmap'])->whereIn('kind', ['roadmap_like', 'roadmap_save'])->count());

        // The cacheable public page renders the counts and the thread for everybody, without a session.
        auth()->logout();
        $this->get('/learn/'.$slug)->assertOk()->assertSee('Great path, thank you')->assertSee('data-comment-form', false)->assertSee('data-mark="like"', false);
        $this->get('/learn')->assertOk()->assertSee('data-social', false);
        $this->getJson('/api/v1/roadmaps/'.$slug)->assertOk()->assertJsonPath('counts.likes', 1)->assertJsonPath('author.username', 'owner_o');

        // The personal state of the page: which of these the visitor already marked.
        $this->actingAs($fan)->getJson('/learn/me/state?ids='.$id.'&roadmap='.$id)->assertOk()->assertJsonPath('marks.'.$id, ['like', 'save']);
    }

    public function test_hiding_a_roadmap_through_moderation_uses_the_roadmaps_own_hide_path(): void
    {
        [$owner, $id, $slug] = $this->community();
        $mod = $this->moderator();
        $fan = $this->member();
        $this->assertNotNull(app(Subjects::class)->load('roadmap', $id));
        $this->assertSame(1, DB::table('social_points')->where(['user_id' => $owner->id, 'kind' => 'roadmap_publish'])->count());

        app(Actions::class)->setHidden($mod, 'roadmap', $id, true, false, 'spam');
        app(Actions::class)->setHidden($mod, 'roadmap', $id, true);   // idempotent
        $this->assertNotNull(DB::table('roadmaps')->where('id', $id)->value('hidden_at'));
        $this->assertSame(1, DB::table('audit_log')->where(['action' => 'roadmap.hide', 'subject_id' => (string) $id])->count());
        $this->assertNull(app(Subjects::class)->load('roadmap', $id));
        $this->get('/learn/'.$slug)->assertNotFound();
        $this->actingAs($fan)->postJson('/community/mark', ['kind' => 'like', 'type' => 'roadmap', 'id' => $id, 'on' => 1])->assertStatus(422)->assertJson(['error' => 'not_found']);
        $this->assertSame(0, DB::table('social_points')->where(['user_id' => $owner->id, 'kind' => 'roadmap_publish'])->count());   // the owner's points vanish with it

        app(Actions::class)->setHidden($mod, 'roadmap', $id, false);
        $this->get('/learn/'.$slug)->assertOk();
        $this->assertSame(1, DB::table('social_points')->where(['user_id' => $owner->id, 'kind' => 'roadmap_publish'])->count());
    }

    public function test_reports_for_a_roadmap_reach_the_review_queue_and_deleting_cleans_everything(): void
    {
        [$owner, $id] = $this->community();
        $fan = $this->member();
        app(ReportService::class)->file($fan->id, '127.0.0.1', ['roadmap_id' => $id], 'spam', null);
        app(ReportService::class)->file($fan->id, '127.0.0.1', ['roadmap_id' => $id], 'spam', null);   // merged, not duplicated
        $this->assertSame(1, DB::table('reports')->where('roadmap_id', $id)->count());
        $items = app(ReviewQueue::class)->items();
        $this->assertSame('roadmap', collect($items)->firstWhere('id', $id)['type']);

        $this->term('zzbadword', 2);
        DB::table('roadmaps')->where('id', $id)->update(['summary_en' => 'about zzbadword here']);
        $this->assertSame(Scanner::SCANNED, app(Scanner::class)->scan('roadmap', $id));
        $this->assertSame(Scanner::UNCHANGED, app(Scanner::class)->scan('roadmap', $id));
        $this->assertSame(1, DB::table('moderation_flags')->where(['subject_type' => 'roadmap', 'subject_id' => $id, 'status' => 'open'])->count());

        $this->actingAs($fan)->postJson('/community/mark', ['kind' => 'like', 'type' => 'roadmap', 'id' => $id, 'on' => 1])->assertOk();
        app(Actions::class)->delete($this->admin(), 'roadmap', $id, 'test');
        $this->assertSame(0, DB::table('roadmaps')->where('id', $id)->count());
        $this->assertSame(0, DB::table('social_marks')->where('subject_type', 'roadmap')->count());
        $this->assertSame(0, DB::table('reports')->where('roadmap_id', $id)->where('status', 'open')->count());
    }

    public function test_publishing_awards_points_once_however_often_the_event_arrives(): void
    {
        $alice = $this->member();
        $id = $this->roadmap('Points path', '', by: $alice, official: false, ytIds: ['aaaaaaaaaaa', 'bbbbbbbbbbb']);
        $rows = fn () => DB::table('social_points')->where(['user_id' => $alice->id, 'kind' => 'roadmap_publish', 'ref_id' => $id])->get();
        $this->assertCount(1, $rows());
        $this->assertSame(5 + 2, (int) $rows()[0]->pts);   // base + one per real lesson

        foreach (range(1, 3) as $_) {   // at-least-once delivery, retries, a second listener run
            event(new RoadmapPublished($id, $alice->id, 'community'));
            Points::roadmap($id);
        }
        $this->assertCount(1, $rows());

        // A learner starts, then completes: the owner earns once each, repeats change nothing, and un-doing takes it back.
        $learner = $this->member();
        $steps = DB::table('roadmap_steps')->where('roadmap_id', $id)->pluck('id');
        $progress = app(Progress::class);
        $progress->set($learner->id, (int) $steps[0], true, 1000, app(RoadmapCatalog::class));
        $progress->set($learner->id, (int) $steps[0], true, 1000, app(RoadmapCatalog::class));
        $this->assertSame(1, DB::table('social_points')->where(['user_id' => $alice->id, 'kind' => 'roadmap_start', 'ref2' => $learner->id])->count());
        $this->assertSame(0, DB::table('social_points')->where(['user_id' => $alice->id, 'kind' => 'roadmap_complete'])->count());
        $progress->set($learner->id, (int) $steps[1], true, 1001, app(RoadmapCatalog::class));
        $progress->set($learner->id, (int) $steps[1], true, 1001, app(RoadmapCatalog::class));
        $this->assertSame(1, DB::table('social_points')->where(['user_id' => $alice->id, 'kind' => 'roadmap_complete', 'ref2' => $learner->id])->count());
        $progress->set($learner->id, (int) $steps[1], false, 2000, app(RoadmapCatalog::class));
        $this->assertSame(0, DB::table('social_points')->where(['user_id' => $alice->id, 'kind' => 'roadmap_complete'])->count());

        // The owner's own progress earns nothing; unpublishing removes the publish points.
        $progress->set($alice->id, (int) $steps[0], true, 3000, app(RoadmapCatalog::class));
        $this->assertSame(0, DB::table('social_points')->where(['user_id' => $alice->id, 'ref2' => $alice->id])->count());
        app(RoadmapBuilder::class)->unpublish($alice, $id, (int) DB::table('roadmaps')->where('id', $id)->value('version'));
        $this->assertCount(0, $rows());
    }

    public function test_the_roadmap_moderation_holds_and_rejects_by_term_weight(): void
    {
        $this->term('zzmild', 2);      // 0.65: a match, below the automatic-hide band
        $this->term('zzsevere', 3);    // 0.9: in the band
        $author = $this->member();
        $check = app(ScannerRoadmapModeration::class);
        $this->assertSame('allow', $check->check(['A clean title', 'Some notes'], $author)['verdict']);
        $this->assertSame('hold', $check->check(['A zzmild title'], $author)['verdict']);
        $this->assertSame('reject', $check->check(['A zzsevere title'], $author)['verdict']);
        $this->assertInstanceOf(ScannerRoadmapModeration::class, app(RoadmapModeration::class));

        $id = $this->roadmap('A zzmild title', '', by: $author, official: false, publish: false);
        $b = app(RoadmapBuilder::class);
        try {
            $b->publish($author, $id, (int) DB::table('roadmaps')->where('id', $id)->value('version'));
            $this->fail('a held roadmap was published');
        } catch (RoadmapInvalid $e) {
            $this->assertSame('held_for_review', $e->getMessage());
        }
        $rejected = $this->roadmap('A zzsevere title', '', by: $author, official: false, publish: false);
        try {
            $b->publish($author, $rejected, (int) DB::table('roadmaps')->where('id', $rejected)->value('version'));
            $this->fail('a rejected roadmap was published');
        } catch (RoadmapInvalid $e) {
            $this->assertSame('rejected', $e->getMessage());
        }
        $this->assertFalse((bool) DB::table('roadmaps')->where('id', $rejected)->value('published'));
    }

    public function test_usernames_follow_the_moderation_term_lists(): void
    {
        $this->term('zzbadword', 2);
        $screen = app(TermScreen::class);
        $this->assertTrue($screen->blocks('zzbadword'));
        $this->assertFalse($screen->blocks('friendly_person'));
    }

    public function test_changing_a_username_queues_a_profile_scan(): void
    {
        Queue::fake();
        $u = User::factory()->create();
        Queue::assertPushed(ScanContent::class, 1);
        $u->forceFill(['username' => 'brand_new', 'username_key' => 'brand_new'])->save();
        Queue::assertPushed(ScanContent::class, 2);
    }
}
