<?php

namespace Tests\Feature;

use App\Domain\Admin\Moderation;
use App\Domain\Roadmaps\CategoryBuilder;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Laravel\Sanctum\Sanctum;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

class RoadmapSiteTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    private function slug(int $id): string
    {
        return (string) DB::table('roadmaps')->where('id', $id)->value('slug');
    }

    public function test_public_pages_in_both_languages_with_badges_and_seo(): void
    {
        $cat = app(CategoryBuilder::class)->create($this->admin(), ['name_fa' => 'برنامه نویسی', 'name_en' => 'Programming', 'published' => true]);
        $official = $this->roadmap('Python course', 'دوره پایتون', ['category_id' => $cat, 'summary_en' => 'Learn Python', 'description_en' => 'Some **bold** text']);
        $alice = $this->member(['name' => 'Alice Wonder', 'username' => 'alice_wonder']);
        $mine = $this->roadmap('Alice guitar', 'گیتار آلیس', by: $alice, official: false);

        $this->get('/learn')->assertOk()->assertSee('دوره پایتون')->assertSee('رسمی')->assertSee('جامعه')->assertSee('alice_wonder')->assertDontSee('Alice Wonder')->assertSee('rel="canonical"', false)->assertSee('hreflang="en"', false);
        $this->get('/en/learn')->assertOk()->assertSee('Python course')->assertSee('Official')->assertSee('Community')->assertSee('Programming');
        $this->get('/en/learn?origin=official')->assertOk()->assertDontSee('Alice guitar');
        $this->get('/en/learn?origin=community')->assertOk()->assertSee('Alice guitar')->assertDontSee('Python course');
        $this->get('/en/learn/c/'.DB::table('roadmap_categories')->value('slug'))->assertOk()->assertSee('Python course')->assertSee('BreadcrumbList', false);
        $page = $this->get('/en/learn/'.$this->slug($official))->assertOk()->assertSee('Pisheyar team')->assertSee('"@type":"Course"', false)->assertSee('<strong>bold</strong>', false)->assertSee('data-social', false)->assertSee('id="comments"', false);
        $this->assertStringContainsString('rel="canonical" href="http://localhost/en/learn/'.$this->slug($official).'"', $page->getContent());
        $this->get('/en/learn/'.$this->slug($mine))->assertOk()->assertSee('alice_wonder');
        $this->get('/learn/does-not-exist')->assertNotFound();
        $this->assertStringNotContainsString('set-cookie', strtolower(implode(',', array_keys($this->get('/learn')->headers->all()))));   // anonymous and cacheable
    }

    public function test_search_page_shows_related_when_there_are_few_hits_and_a_suggestion(): void
    {
        $this->roadmap('Photography masterclass', 'عکاسی');
        $this->roadmap('Photo editing', 'ویرایش عکس', ['tags' => ['photography']]);
        $this->get('/en/learn?q=photografy')->assertOk()->assertSee('Did you mean')->assertSee('photography');
        $this->get('/en/learn?q=zzzznothing')->assertOk()->assertSee('Related roadmaps');
    }

    public function test_lesson_page_and_subtitle_downloads_with_fallback(): void
    {
        $hub = $this->hubVideo('aaaaaaaaaaa');
        $id = $this->roadmap('Lessons', '', ytIds: ['aaaaaaaaaaa']);
        $step = (int) DB::table('roadmap_steps')->value('id');
        $base = '/en/learn/'.$this->slug($id).'/lesson/'.$step;
        $this->get($base)->assertOk()->assertSee('youtube-nocookie.com/embed/aaaaaaaaaaa', false)->assertSee('"@type":"VideoObject"', false)->assertSee('en.vtt', false)->assertSee('fa.srt', false);
        $this->get($base.'/en.vtt')->assertOk()->assertHeader('Content-Type', 'text/vtt; charset=utf-8')->assertSee('WEBVTT');
        $this->assertStringContainsString('00:00:01,000 --> 00:00:03,000', (string) $this->get($base.'/en.srt')->assertOk()->getContent());
        $other = $this->addRevision($hub['video'], 'en', null, 'Other');
        app(Moderation::class)->setHidden($this->admin(), 'revision', $hub['revisions']['en']->id, true);
        $this->get($base.'/en.vtt')->assertOk()->assertSee('Other en');                 // falls back to the visible revision
        app(Moderation::class)->setHidden($this->admin(), 'revision', $other->id, true);
        $this->get($base.'/en.vtt')->assertNotFound();
        $this->get('/en/learn/'.$this->slug($id).'/lesson/999999')->assertNotFound();
    }

    public function test_hidden_and_draft_roadmaps_are_not_public_anywhere(): void
    {
        $draft = $this->roadmap('Draft one', '', publish: false);
        $hidden = $this->roadmap('Hidden one', '');
        DB::table('roadmaps')->where('id', $hidden)->update(['hidden_at' => now()]);
        $this->get('/en/learn/'.$this->slug($draft))->assertNotFound();
        $this->get('/en/learn/'.$this->slug($hidden))->assertNotFound();
        $this->get('/en/learn')->assertDontSee('Draft one')->assertDontSee('Hidden one');
        $this->getJson('/api/v1/roadmaps')->assertJsonPath('total', 0);
        $this->getJson('/api/v1/roadmaps/'.$this->slug($hidden))->assertNotFound();
        $this->assertStringNotContainsString($this->slug($hidden), (string) $this->get('/sitemap.xml')->getContent());
    }

    public function test_sitemap_lists_learn_pages_in_both_languages(): void
    {
        $id = $this->roadmap('Sitemap roadmap', '');
        $xml = (string) $this->get('/sitemap.xml')->assertOk()->getContent();
        $this->assertStringContainsString('http://localhost/learn/'.$this->slug($id), $xml);
        $this->assertStringContainsString('http://localhost/en/learn/'.$this->slug($id), $xml);
        $this->assertStringContainsString('hreflang="x-default"', $xml);
    }

    public function test_api_lists_searches_and_details_with_origin_and_track_ids(): void
    {
        $hub = $this->hubVideo('aaaaaaaaaaa');
        $official = $this->roadmap('Python API', 'پایتون', ['tags' => ['python']], ytIds: ['aaaaaaaaaaa']);
        $alice = $this->member(['name' => 'Alice', 'username' => 'alice_pub']);
        $community = $this->roadmap('Python by Alice', '', ['tags' => ['python']], by: $alice, official: false);
        $this->getJson('/api/v1/roadmaps')->assertOk()->assertJsonPath('total', 2)->assertJsonStructure(['items' => [['id', 'slug', 'origin', 'author', 'title' => ['fa', 'en'], 'level', 'learners']], 'next_cursor']);
        $this->getJson('/api/v1/roadmaps?origin=community')->assertJsonPath('items.0.origin', 'community')->assertJsonPath('items.0.author.name', 'alice_pub')->assertJsonPath('items.0.author.username', 'alice_pub');
        $this->getJson('/api/v1/roadmaps?origin=official')->assertJsonPath('items.0.origin', 'official')->assertJsonPath('items.0.author', null);
        $this->getJson('/api/v1/roadmaps?q=pyton')->assertJsonPath('total', 2);
        $this->getJson('/api/v1/roadmaps/suggest?q=pyth')->assertOk()->assertJsonStructure(['roadmaps', 'categories']);
        $this->getJson('/api/v1/roadmaps/categories')->assertOk()->assertJsonStructure(['categories']);
        $d = $this->getJson('/api/v1/roadmaps/'.$this->slug($official))->assertOk();
        $d->assertJsonPath('sections.0.lessons.0.subtitles.en.revision_id', $hub['revisions']['en']->id)->assertJsonPath('sections.0.lessons.0.subtitles.fa.track_id', $hub['revisions']['fa']->track_id);
        $this->assertSame($community, $d->json('similar.0.id'));
    }

    public function test_progress_is_private_idempotent_and_ordered_by_timestamp(): void
    {
        $id = $this->roadmap('Progress', '', ytIds: ['aaaaaaaaaaa', 'bbbbbbbbbbb']);
        [$s1, $s2] = DB::table('roadmap_steps')->orderBy('id')->pluck('id')->all();
        $this->putJson("/api/v1/me/roadmaps/steps/$s1/progress", ['done' => true])->assertUnauthorized();
        $u = $this->member();
        Sanctum::actingAs($u);
        $this->putJson("/api/v1/me/roadmaps/steps/$s1/progress", ['done' => true, 'ts' => 2000])->assertOk()->assertJsonPath('done', 1)->assertJsonPath('total', 2);
        $this->putJson("/api/v1/me/roadmaps/steps/$s1/progress", ['done' => true, 'ts' => 2000])->assertOk()->assertJsonPath('done', 1);   // retry changes nothing
        $this->putJson("/api/v1/me/roadmaps/steps/$s1/progress", ['done' => false, 'ts' => 1000])->assertOk()->assertJsonPath('done', 1);   // late older write ignored
        $this->putJson("/api/v1/me/roadmaps/steps/$s2/progress", ['done' => true, 'ts' => 3000]);
        $this->assertSame(1, DB::table('roadmap_progress')->where('step_id', $s1)->count());
        $this->assertSame(1, (int) DB::table('roadmaps')->where('id', $id)->value('learners_count'));    // one learner, two steps
        $this->getJson("/api/v1/me/roadmaps/progress?ids=$id&roadmap=$id")->assertJsonPath("progress.$id.done", 2)->assertJsonCount(2, 'done_step_ids');
        $this->putJson("/api/v1/me/roadmaps/steps/$s1/progress", ['done' => false, 'ts' => 4000])->assertJsonPath('done', 1);
        $this->putJson('/api/v1/me/roadmaps/steps/999999/progress', ['done' => true])->assertNotFound();
        // another user's progress is separate
        Sanctum::actingAs($this->member());
        $this->getJson("/api/v1/me/roadmaps/progress?ids=$id")->assertJsonPath("progress.$id.done", 0);
    }

    public function test_web_state_endpoint_is_anonymous_safe_and_never_cached(): void
    {
        $id = $this->roadmap('State', '');
        $r = $this->getJson("/learn/me/state?ids=$id")->assertOk()->assertJsonPath('signed_in', false);
        $this->assertStringContainsString('no-store', (string) $r->headers->get('Cache-Control'));
        $this->actingAs($this->member())->getJson("/learn/me/state?ids=$id&roadmap=$id")->assertJsonPath('signed_in', true)->assertJsonStructure(['csrf', 'progress', 'done']);
        $step = (int) DB::table('roadmap_steps')->value('id');
        $this->postJson('/learn/me/progress', ['step_id' => $step, 'done' => true])->assertOk()->assertJsonPath('ok', true);
        $this->getJson('/learn/me/for-you?lang=en')->assertOk()->assertJsonPath('signed_in', true);
    }

    public function test_user_builder_flow_and_isolation_over_http(): void
    {
        $this->fakeYoutube();
        $alice = $this->member();
        $bob = $this->member();
        $this->get('/learn/my')->assertRedirect('/login');
        $this->actingAs($alice)->post('/learn/my', ['title_en' => 'My path', 'title_fa' => '', 'level' => 'beginner'])->assertRedirect();
        $id = (int) DB::table('roadmaps')->value('id');
        $this->assertSame('community', DB::table('roadmaps')->where('id', $id)->value('origin'));
        $this->get("/learn/my/$id")->assertOk()->assertSee('My path');
        $this->get('/learn/my')->assertOk()->assertSee('My path');
        $this->post("/learn/my/$id/section-add", ['v' => 1, 'title_en' => 'S'])->assertRedirect();
        $this->post("/learn/my/$id/save", ['v' => 1, 'title_en' => 'Stale', 'level' => 'beginner'])->assertSessionHasErrors('roadmap');   // stale version -> conflict message
        $this->assertSame('My path', DB::table('roadmaps')->where('id', $id)->value('title_en'));
        $this->post("/learn/my/$id/feature", ['on' => 1])->assertSessionHasErrors('roadmap');           // forbidden for users
        $this->actingAs($bob)->get("/learn/my/$id")->assertNotFound();
        $this->post("/learn/my/$id/save", ['v' => 2, 'title_en' => 'Bob', 'level' => 'beginner'])->assertSessionHasErrors('roadmap');
        $this->assertSame('My path', DB::table('roadmaps')->where('id', $id)->value('title_en'));
        $this->get('/learn/my/lookup?link=notalink')->assertStatus(422);
        $this->get('/learn/my/lookup?link=https://youtu.be/aaaaaaaaaaa')->assertOk()->assertJsonPath('title', 'Intro to Python');
    }

    public function test_admin_area_permissions_and_moderation_actions(): void
    {
        $alice = $this->member();
        $id = $this->roadmap('Alice public', '', by: $alice, official: false);
        $this->actingAs($this->member())->get('/admin/roadmaps')->assertForbidden();
        $mod = $this->moderator();
        $this->actingAs($mod)->withSession($this->staffSession())->get('/admin/roadmaps')->assertOk()->assertSee('Alice public');
        $this->get('/admin/roadmaps/new')->assertForbidden();
        $this->get('/admin/roadmaps/categories')->assertForbidden();
        $this->post("/admin/roadmaps/$id/hide", ['reason' => 'off topic'])->assertRedirect();
        $this->assertNotNull(DB::table('roadmaps')->where('id', $id)->value('hidden_at'));
        $this->get('/en/learn/'.$this->slug($id))->assertNotFound();
        $this->post("/admin/roadmaps/$id/promote")->assertSessionHasErrors('roadmap');                 // moderators cannot promote
        $this->post("/admin/roadmaps/$id/save", ['v' => 99, 'title_en' => 'x', 'level' => 'beginner'])->assertSessionHasErrors('roadmap');
        $admin = $this->admin();
        $this->actingAs($admin)->withSession($this->staffSession())->post("/admin/roadmaps/$id/unhide")->assertRedirect();
        $this->post("/admin/roadmaps/$id/promote")->assertRedirect();
        $this->post("/admin/roadmaps/$id/feature", ['on' => 1])->assertRedirect();
        $this->assertSame(['official', 1], [DB::table('roadmaps')->where('id', $id)->value('origin'), (int) DB::table('roadmaps')->where('id', $id)->value('featured')]);
        $this->get("/admin/roadmaps/$id")->assertOk()->assertSee('Alice public');
        $this->get("/admin/roadmaps/$id/preview")->assertOk()->assertSee('noindex', false);
        $this->get('/admin/roadmaps/categories')->assertOk();
        $this->get('/admin/roadmaps/synonyms')->assertOk();
        $this->post('/admin/roadmaps/synonyms', ['terms' => 'only-one'])->assertSessionHasErrors('terms');
        $this->post('/admin/roadmaps/synonyms', ['terms' => 'git, گیت'])->assertRedirect();
        $this->post('/admin/roadmaps/categories', ['name_fa' => 'هنر', 'name_en' => 'Art', 'published' => 1])->assertRedirect();
        $cat = (int) DB::table('roadmap_categories')->value('id');
        $this->postJson('/admin/roadmaps/categories/tree', ['token' => 'stale', 'items' => [['id' => $cat, 'parent_id' => null]]])->assertStatus(409);
        $this->postJson('/admin/roadmaps/categories/tree', ['token' => CategoryBuilder::token(), 'items' => [['id' => $cat, 'parent_id' => null]]])->assertOk();
        $this->assertTrue(DB::table('audit_log')->whereIn('action', ['roadmap.hide', 'roadmap.promote', 'roadmap.synonyms.save', 'roadmap.category.create'])->count() >= 4);
    }
}
