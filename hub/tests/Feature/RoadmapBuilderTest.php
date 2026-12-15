<?php

namespace Tests\Feature;

use App\Domain\Admin\Moderation;
use App\Domain\Roadmaps\CategoryBuilder;
use App\Domain\Roadmaps\RoadmapBuilder;
use App\Domain\Roadmaps\RoadmapCatalog;
use App\Domain\Roadmaps\RoadmapForbidden;
use App\Domain\Roadmaps\RoadmapInvalid;
use App\Domain\Roadmaps\RoadmapModeration;
use App\Domain\Roadmaps\RoadmapPublished;
use App\Domain\Roadmaps\SubtitleChoices;
use App\Domain\Roadmaps\VersionConflict;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

class RoadmapBuilderTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    private function b(): RoadmapBuilder
    {
        return app(RoadmapBuilder::class);
    }

    public function test_adding_a_lesson_from_a_link_fetches_title_and_picks_the_default_subtitles(): void
    {
        $hub = $this->hubVideo('dQw4w9WgXcQ');
        $admin = $this->admin();
        $this->fakeYoutube();
        $id = $this->b()->create($admin, ['title_en' => 'T', 'level' => 'beginner'], true);
        $v = $this->b()->addSection($admin, $id, 1, ['title_en' => 'S']);
        $sid = (int) DB::table('roadmap_sections')->value('id');
        $this->b()->addStep($admin, $id, $v, $sid, 'https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=5');
        $step = DB::table('roadmap_steps')->first();
        $this->assertSame('dQw4w9WgXcQ', $step->youtube_id);
        $this->assertSame('Intro to Python', $step->yt_title);
        $this->assertSame($hub['video']->id, (int) $step->video_id);
        $this->assertSame($hub['revisions']['en']->id, (int) $step->rev_en_id);
        $this->assertSame($hub['revisions']['fa']->id, (int) $step->rev_fa_id);
        $this->expectException(RoadmapInvalid::class);
        $this->b()->addStep($admin, $id, 3, $sid, 'https://example.com/not-youtube');
    }

    public function test_picking_a_revision_of_another_video_or_language_is_refused(): void
    {
        $a = $this->hubVideo('aaaaaaaaaaa');
        $b = $this->hubVideo('bbbbbbbbbbb');
        $id = $this->roadmap('X', '', ytIds: ['aaaaaaaaaaa']);
        $step = (int) DB::table('roadmap_steps')->value('id');
        $v = (int) DB::table('roadmaps')->where('id', $id)->value('version');
        $this->expectException(RoadmapInvalid::class);
        $this->b()->updateStep($this->admin(), $id, $v, $step, ['rev_en_id' => $b['revisions']['en']->id]);
    }

    public function test_stale_versions_conflict_and_write_nothing(): void
    {
        $id = $this->roadmap('Versioned', '');
        $admin = User::query()->where('role', 'admin')->first();
        $v = (int) DB::table('roadmaps')->where('id', $id)->value('version');
        $this->b()->update($admin, $id, $v, ['title_en' => 'First editor', 'level' => 'beginner']);
        try {
            $this->b()->update($admin, $id, $v, ['title_en' => 'Second editor', 'level' => 'beginner']);
            $this->fail('expected a conflict');
        } catch (VersionConflict $e) {
            $this->assertSame($v + 1, $e->currentVersion);
        }
        $this->assertSame('First editor', DB::table('roadmaps')->where('id', $id)->value('title_en'));
    }

    public function test_reordering_sections_and_moving_steps_between_sections(): void
    {
        $admin = $this->admin();
        $id = $this->roadmap('Order', '', ytIds: ['aaaaaaaaaaa', 'bbbbbbbbbbb'], by: $admin);
        $v = (int) DB::table('roadmaps')->where('id', $id)->value('version');
        $v = $this->b()->addSection($admin, $id, $v, ['title_en' => 'Second']);
        [$s1, $s2] = DB::table('roadmap_sections')->orderBy('id')->pluck('id')->map(fn ($i) => (int) $i)->all();
        [$t1, $t2] = DB::table('roadmap_steps')->orderBy('id')->pluck('id')->map(fn ($i) => (int) $i)->all();
        $v = $this->b()->reorderSections($admin, $id, $v, [$s2, $s1]);
        $v = $this->b()->reorderSteps($admin, $id, $v, [$s1 => [$t1], $s2 => [$t2]]);
        $this->assertSame([$s2, $s1], DB::table('roadmap_sections')->orderBy('sort_order')->pluck('id')->map(fn ($i) => (int) $i)->all());
        $this->assertSame($s2, (int) DB::table('roadmap_steps')->where('id', $t2)->value('section_id'));
        $this->expectException(RoadmapInvalid::class);          // a list that misses a step is refused
        $this->b()->reorderSteps($admin, $id, $v, [$s1 => [$t1], $s2 => []]);
    }

    public function test_a_hidden_chosen_revision_falls_back_to_the_best_visible_one_and_is_flagged(): void
    {
        $hub = $this->hubVideo('aaaaaaaaaaa');
        $second = $this->addRevision($hub['video'], 'en', null, 'Better');
        $id = $this->roadmap('Fallback', '', ytIds: ['aaaaaaaaaaa']);
        $chosen = $hub['revisions']['en'];
        $this->assertSame($chosen->id, (int) DB::table('roadmap_steps')->value('rev_en_id'));
        $this->assertFalse(app(SubtitleChoices::class)->resolve($hub['video']->id, $chosen->id, 'en')['fallback']);
        app(Moderation::class)->setHidden($this->admin(), 'revision', $chosen->id, true);
        $res = app(SubtitleChoices::class)->resolve($hub['video']->id, $chosen->id, 'en');
        $this->assertTrue($res['fallback']);
        $this->assertSame($second->id, $res['revision_id']);
        $detail = app(RoadmapCatalog::class)->detail(DB::table('roadmaps')->where('id', $id)->value('slug'), 'en');
        $this->assertSame(1, $detail['attention']);
        // when nothing visible is left there is no subtitle, and it is still flagged
        app(Moderation::class)->setHidden($this->admin(), 'revision', $second->id, true);
        $this->assertNull(app(SubtitleChoices::class)->resolve($hub['video']->id, $chosen->id, 'en'));
        $this->assertSame(1, app(RoadmapCatalog::class)->detail(DB::table('roadmaps')->where('id', $id)->value('slug'), 'en')['attention']);
    }

    public function test_banned_authors_revisions_are_not_served(): void
    {
        $author = $this->member();
        $hub = $this->hubVideo('aaaaaaaaaaa', ['en'], $author->id);
        $author->forceFill(['banned_at' => now()])->save();
        $this->assertNull(app(SubtitleChoices::class)->resolve($hub['video']->id, $hub['revisions']['en']->id, 'en'));
        $this->assertFalse(app(SubtitleChoices::class)->belongs($hub['revisions']['en']->id, $hub['video']->id, 'en'));
    }

    public function test_users_edit_only_their_own_community_roadmaps_and_never_create_official_ones(): void
    {
        $alice = $this->member();
        $bob = $this->member();
        $id = $this->roadmap('Alice path', '', by: $alice, official: false, publish: false);
        $v = (int) DB::table('roadmaps')->where('id', $id)->value('version');
        $this->assertSame('community', DB::table('roadmaps')->where('id', $id)->value('origin'));
        try {
            $this->b()->update($bob, $id, $v, ['title_en' => 'Hijack', 'level' => 'beginner']);
            $this->fail('bob edited alice');
        } catch (RoadmapForbidden) {
        }
        try {
            $this->b()->create($alice, ['title_en' => 'Official?', 'level' => 'beginner'], true);
            $this->fail('a user created an official roadmap');
        } catch (RoadmapForbidden) {
        }
        $this->expectException(RoadmapForbidden::class);
        $this->b()->setFeatured($alice, $id, true);
    }

    public function test_official_roadmaps_are_admin_only_even_for_their_promoted_author(): void
    {
        $alice = $this->member();
        $id = $this->roadmap('Community gem', '', by: $alice, official: false);
        $admin = $this->admin();
        $this->b()->promote($admin, $id);
        $row = DB::table('roadmaps')->where('id', $id)->first();
        $this->assertSame('official', $row->origin);
        $this->assertSame($alice->id, (int) $row->created_by);            // original author stays credited
        $this->assertSame($admin->id, (int) $row->promoted_by);
        $card = app(RoadmapCatalog::class)->cards([$id], 'en')[0];
        $this->assertSame('official', $card['origin']);
        $this->assertSame($alice->username, $card['author']['name']);   // the public name is the username
        $this->assertTrue(DB::table('audit_log')->where('action', 'roadmap.promote')->exists());
        $this->expectException(RoadmapForbidden::class);
        $this->b()->update($alice, $id, (int) $row->version, ['title_en' => 'Still mine', 'level' => 'beginner']);
    }

    public function test_publishing_limits_for_new_accounts_and_per_day_and_the_published_event(): void
    {
        Event::fake([RoadmapPublished::class]);
        $new = User::factory()->create();   // created just now
        $id = $this->roadmap('Too early', '', by: $new, official: false, publish: false);
        try {
            $this->b()->publish($new, $id, (int) DB::table('roadmaps')->where('id', $id)->value('version'));
            $this->fail('new account published');
        } catch (RoadmapInvalid $e) {
            $this->assertSame('account_too_new', $e->getMessage());
        }
        $alice = $this->member();
        config(['roadmaps.limits.user_publish_per_day' => 2]);
        $this->roadmap('One', '', by: $alice, official: false);
        $this->roadmap('Two', '', by: $alice, official: false);
        $third = $this->roadmap('Three', '', by: $alice, official: false, publish: false);
        try {
            $this->b()->publish($alice, $third, (int) DB::table('roadmaps')->where('id', $third)->value('version'));
            $this->fail('daily limit not enforced');
        } catch (RoadmapInvalid $e) {
            $this->assertSame('publish_limit', $e->getMessage());
        }
        Event::assertDispatchedTimes(RoadmapPublished::class, 2);
    }

    public function test_the_moderation_seam_can_reject_or_hold(): void
    {
        $alice = $this->member();
        $hold = new class implements RoadmapModeration
        {
            public string $verdict = 'hold';

            public function check(array $texts, User $author): array
            {
                return ['verdict' => $this->verdict, 'reason' => 'term list'];
            }
        };
        $this->app->instance(RoadmapModeration::class, $hold);
        $id = $this->roadmap('Spammy', '', by: $alice, official: false, publish: false);
        $v = (int) DB::table('roadmaps')->where('id', $id)->value('version');
        try {
            $this->b()->publish($alice, $id, $v);
            $this->fail('held content was published');
        } catch (RoadmapInvalid $e) {
            $this->assertSame('held_for_review', $e->getMessage());
        }
        $this->assertFalse((bool) DB::table('roadmaps')->where('id', $id)->value('published'));
        $hold->verdict = 'allow';
        $v = $this->b()->publish($alice, $id, $v);
        $hold->verdict = 'hold';   // a later edit of the live roadmap is re-checked and takes it offline
        $this->b()->update($alice, $id, $v, ['title_en' => 'Edited', 'level' => 'beginner']);
        $this->assertFalse((bool) DB::table('roadmaps')->where('id', $id)->value('published'));
        $hold->verdict = 'allow';
        $v = $this->b()->publish($alice, $id, (int) DB::table('roadmaps')->where('id', $id)->value('version'));
        $hold->verdict = 'reject';
        $this->expectException(RoadmapInvalid::class);
        $this->b()->update($alice, $id, $v, ['title_en' => 'Worse', 'level' => 'beginner']);
    }

    public function test_links_must_be_https_prerequisites_cannot_loop_and_duplicate_copies_everything(): void
    {
        $admin = $this->admin();
        $a = $this->roadmap('A', '', by: $admin);
        $b = $this->roadmap('B', '', by: $admin);
        $step = (int) DB::table('roadmap_steps')->where('roadmap_id', $a)->value('id');
        $va = (int) DB::table('roadmaps')->where('id', $a)->value('version');
        try {
            $this->b()->updateStep($admin, $a, $va, $step, ['links' => [['label' => 'x', 'url' => 'http://insecure.test']]]);
            $this->fail('http link accepted');
        } catch (RoadmapInvalid) {
        }
        $va = $this->b()->updateStep($admin, $a, $va, $step, ['links' => [['label' => 'Docs', 'url' => 'https://docs.test/x']], 'notes_en' => "```py\nprint(1)\n```"]);
        $va = $this->b()->update($admin, $a, $va, ['title_en' => 'A', 'level' => 'beginner', 'prerequisites' => [$b]]);
        $this->assertSame([$b], DB::table('roadmap_prerequisites')->where('roadmap_id', $a)->pluck('requires_id')->map(fn ($i) => (int) $i)->all());
        $vb = (int) DB::table('roadmaps')->where('id', $b)->value('version');
        $this->expectException(RoadmapInvalid::class);
        try {
            $this->b()->update($admin, $b, $vb, ['title_en' => 'B', 'level' => 'beginner', 'prerequisites' => [$a]]);
        } finally {
            $copy = $this->b()->duplicate($admin, $a);
            $this->assertSame(1, DB::table('roadmap_steps')->where('roadmap_id', $copy)->count());
            $this->assertSame('A (copy)', DB::table('roadmaps')->where('id', $copy)->value('title_en'));
            $this->assertFalse((bool) DB::table('roadmaps')->where('id', $copy)->value('published'));
        }
    }

    public function test_category_tree_nests_without_limit_rejects_cycles_and_conflicting_tokens(): void
    {
        $admin = $this->admin();
        $c = app(CategoryBuilder::class);
        $a = $c->create($admin, ['name_fa' => 'آ', 'name_en' => 'A', 'published' => true]);
        $b = $c->create($admin, ['name_fa' => 'ب', 'name_en' => 'B', 'published' => true, 'parent_id' => $a]);
        $d = $c->create($admin, ['name_fa' => 'د', 'name_en' => 'D', 'published' => true, 'parent_id' => $b]);
        $token = CategoryBuilder::token();
        $c->saveTree($admin, $token, [['id' => $d, 'parent_id' => null], ['id' => $a, 'parent_id' => null], ['id' => $b, 'parent_id' => $d]]);
        $this->assertSame($d, (int) DB::table('roadmap_categories')->where('id', $b)->value('parent_id'));
        try {
            $c->saveTree($admin, CategoryBuilder::token(), [['id' => $a, 'parent_id' => $b], ['id' => $b, 'parent_id' => $a], ['id' => $d, 'parent_id' => null]]);
            $this->fail('cycle accepted');
        } catch (RoadmapInvalid $e) {
            $this->assertSame('category_cycle', $e->getMessage());
        }
        $this->expectException(VersionConflict::class);
        $c->saveTree($admin, $token, [['id' => $a, 'parent_id' => null], ['id' => $b, 'parent_id' => null], ['id' => $d, 'parent_id' => null]]);
    }

    public function test_users_cannot_manage_categories(): void
    {
        $this->expectException(RoadmapForbidden::class);
        app(CategoryBuilder::class)->create($this->member(), ['name_fa' => 'آ', 'name_en' => 'A']);
    }
}
