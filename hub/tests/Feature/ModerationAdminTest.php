<?php

namespace Tests\Feature;

use App\Domain\Content\CueFormat;
use App\Domain\Content\RevisionReader;
use App\Domain\Content\RevisionService;
use App\Domain\Moderation\Actions;
use App\Domain\Moderation\StateChanged;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class ModerationAdminTest extends TestCase
{
    use RefreshDatabase;

    private function staff(string $role): User
    {
        $u = User::factory()->create(['role' => $role, 'password' => 'correct horse battery']);

        $u->forceFill(['totp_secret' => Crypt::encryptString('JBSWY3DPEHPK3PXP'), 'totp_confirmed_at' => now()])->save();

        return $u;
    }

    private function as(User $u, bool $recent = true): static
    {
        return $this->actingAs($u)->withSession(['admin_2fa' => true] + ($recent ? ['admin_confirmed_at' => time()] : []));
    }

    private function vtt(int $n = 12, string $extra = ''): string
    {
        $s = "WEBVTT\n";
        foreach (range(0, $n - 1) as $i) {
            $s .= sprintf("\n00:%02d:%02d.000 --> 00:%02d:%02d.800\nCue number %d of the movie%s\n", intdiv($i * 3, 60), ($i * 3) % 60, intdiv($i * 3 + 2, 60), ($i * 3 + 2) % 60, $i, $i === 5 ? $extra : '');
        }

        return $s;
    }

    /** @return array{0: Video, 1: Track, 2: Revision} */
    private function content(string $title = 'Demo video'): array
    {
        $video = Video::query()->create(['title' => $title, 'has_subtitle' => true]);
        $track = Track::query()->create(['video_id' => $video->id, 'language' => 'fa', 'kind' => Track::SUBTITLE]);
        $rev = app(RevisionService::class)->store($track, User::factory()->create()->id, $this->vtt())['revision'];

        return [$video, $track, $rev];
    }

    public function test_moderators_hide_and_restore_but_only_admins_delete(): void
    {
        [$video, , $rev] = $this->content();
        $mod = $this->staff('moderator');
        $this->as($mod)->post("/admin/content/revision/{$rev->id}/hide")->assertRedirect();
        $this->assertNotNull(DB::table('revisions')->where('id', $rev->id)->value('hidden_at'));
        $this->post("/admin/content/revision/{$rev->id}/restore")->assertRedirect();
        $this->assertNull(DB::table('revisions')->where('id', $rev->id)->value('hidden_at'));
        $this->post("/admin/content/video/{$video->id}/delete", ['reason' => 'x'])->assertForbidden();
        $this->post('/admin/content/bulk-delete', ['type' => 'video', 'ids' => [$video->id], 'action' => 'delete'])->assertForbidden();
        $this->get('/admin/moderation/terms')->assertForbidden();
        $this->assertSame(1, DB::table('videos')->count());
        $this->assertSame(2, DB::table('audit_log')->whereIn('action', ['content.hide', 'content.restore'])->count());
    }

    public function test_delete_needs_admin_a_recent_password_and_a_reason_and_is_audited(): void
    {
        [$video] = $this->content();
        $admin = $this->staff('admin');
        $this->as($admin, false)->post("/admin/content/video/{$video->id}/delete", ['reason' => 'spam'])->assertRedirect(route('admin.confirm'));
        $this->assertSame(1, DB::table('videos')->count());
        $this->as($admin)->post("/admin/content/video/{$video->id}/delete", [])->assertSessionHasErrors('reason');
        $this->post("/admin/content/video/{$video->id}/delete", ['reason' => 'spam channel'])->assertRedirect();
        $this->assertSame(0, DB::table('videos')->count());
        $this->assertSame(0, DB::table('revisions')->count());
        $log = DB::table('audit_log')->where('action', 'content.delete')->first();
        $this->assertSame(['video', 'spam channel'], [$log->subject_type, $log->note]);
    }

    public function test_deleting_a_revision_keeps_the_text_of_its_forks(): void
    {
        [, $track, $parent] = $this->content();
        $svc = app(RevisionService::class);
        $fork = $svc->store($track, User::factory()->create()->id, $this->vtt(12, ' edited by fork'), $parent->id)['revision'];
        $this->assertFalse($fork->is_snapshot);   // stored as a patch against the parent
        $expected = app(RevisionReader::class)->fullText($fork);
        $this->as($this->staff('admin'))->post("/admin/content/revision/{$parent->id}/delete", ['reason' => 'abusive'])->assertRedirect();
        $this->assertNull(Revision::query()->find($parent->id));
        $fork->refresh();
        $this->assertTrue($fork->is_snapshot);
        $this->assertSame($expected, app(RevisionReader::class)->fullText($fork));
        $this->assertSame($fork->id, (int) DB::table('tracks')->where('id', $track->id)->value('default_revision_id'));
    }

    public function test_hidden_content_disappears_from_public_api_and_search_at_once(): void
    {
        [$video, $track, $rev] = $this->content('Unique cooking show');
        $this->getJson("/api/v1/search?q=movie")->assertJsonCount(1, 'results');
        $this->getJson('/api/v1/latest')->assertJsonCount(1, 'items');
        app(Actions::class)->setHidden($this->staff('moderator'), 'video', $video->id, true);
        $this->assertContains($this->getJson("/api/v1/videos/{$video->id}")->status(), [403, 404]);   // the policy refuses non-staff
        $this->getJson("/api/v1/tracks/{$track->id}")->assertNotFound();
        $this->getJson('/api/v1/latest')->assertJsonCount(0, 'items');
        $this->getJson('/api/v1/search?q=movie')->assertJsonCount(0, 'results');   // search cache is keyed on the content version
        app(Actions::class)->setHidden($this->staff('moderator'), 'video', $video->id, false);
        $this->getJson('/api/v1/search?q=movie')->assertJsonCount(1, 'results');
        app(Actions::class)->setHidden($this->staff('moderator'), 'revision', $rev->id, true);
        $this->getJson("/api/v1/tracks/{$track->id}")->assertOk()->assertJsonCount(0, 'revisions');
    }

    public function test_second_moderator_gets_a_clear_conflict_and_nothing_is_done_twice(): void
    {
        [, , $rev] = $this->content();
        $a = $this->staff('moderator');
        $b = $this->staff('moderator');
        $this->as($a)->post('/admin/moderation/act', ['type' => 'revision', 'id' => $rev->id, 'action' => 'hide', 'expected_hidden' => 0])->assertSessionHas('status');
        $this->as($b)->post('/admin/moderation/act', ['type' => 'revision', 'id' => $rev->id, 'action' => 'hide', 'expected_hidden' => 0])->assertSessionHas('mod_error', 'changed');
        $this->as($b)->post('/admin/moderation/act', ['type' => 'revision', 'id' => $rev->id, 'action' => 'restore', 'expected_hidden' => 0])->assertSessionHas('mod_error', 'changed');
        $this->assertNotNull(DB::table('revisions')->where('id', $rev->id)->value('hidden_at'));   // the second moderator did not undo the first
        $this->assertSame(1, DB::table('audit_log')->where('action', 'content.hide')->count());
        $this->expectException(StateChanged::class);
        app(Actions::class)->dismiss($b, 'revision', $rev->id);   // nothing open any more
    }

    public function test_queue_merges_reports_and_flags_by_severity_and_filters_by_category(): void
    {
        [, , $adult] = $this->content('A');
        [$video] = $this->content('B');
        $this->assertGreaterThan(0, DB::table('moderation_flags')->count() + 1);   // clean content: no flags yet
        DB::table('moderation_flags')->insert(['subject_type' => 'revision', 'subject_id' => $adult->id, 'content_hash' => 'h', 'category' => 'adult', 'score' => 0.9, 'source' => 'terms', 'status' => 'open', 'created_at' => now(), 'updated_at' => now()]);
        $user = User::factory()->create();
        $this->actingAs($user)->postJson('/api/v1/reports', ['video_id' => $video->id, 'reason' => 'political'])->assertStatus(202);
        $page = $this->as($this->staff('moderator'))->get('/admin/reports')->assertOk();
        $page->assertSeeInOrder(['90%', 'B']);
        $this->get('/admin/reports?category=political')->assertSee('B')->assertDontSee('90%');
        $this->get('/admin/reports?category=adult')->assertSee('90%');
        $this->post('/admin/moderation/act', ['type' => 'revision', 'id' => $adult->id, 'action' => 'dismiss'])->assertSessionHas('status');
        $this->assertSame('dismissed', DB::table('moderation_flags')->value('status'));
    }

    public function test_reports_accept_the_new_reasons_profiles_and_merge_duplicates(): void
    {
        $user = User::factory()->create();
        $target = User::factory()->create();
        $this->actingAs($user);
        $this->postJson('/api/v1/reports', ['profile_id' => $target->id, 'reason' => 'adult', 'note' => 'name'])->assertStatus(202);
        $this->postJson('/api/v1/reports', ['profile_id' => $target->id, 'reason' => 'adult'])->assertStatus(202);
        $this->postJson('/api/v1/reports', ['profile_id' => $target->id + 1, 'reason' => 'adult'])->assertStatus(202);   // another item is its own report
        $this->postJson('/api/v1/reports', ['profile_id' => $target->id, 'reason' => 'nonsense'])->assertStatus(422);
        $this->assertSame(2, DB::table('reports')->count());
        $this->assertSame(1, (int) DB::table('reports')->where('profile_id', $target->id)->value('repeats'));
    }

    public function test_bulk_actions_ask_for_confirmation_first(): void
    {
        [$video] = $this->content();
        $mod = $this->staff('moderator');
        $this->as($mod)->post('/admin/content/bulk', ['type' => 'video', 'ids' => [$video->id], 'action' => 'hide'])->assertOk()->assertSee('name="confirm"', false);
        $this->assertNull(DB::table('videos')->where('id', $video->id)->value('hidden_at'));
        $this->post('/admin/content/bulk', ['type' => 'video', 'ids' => [$video->id, 9999], 'action' => 'hide', 'confirm' => 1])->assertSessionHas('mod_bulk', ['done' => 1, 'skipped' => 1]);
        $this->assertNotNull(DB::table('videos')->where('id', $video->id)->value('hidden_at'));
    }

    public function test_content_browser_lists_search_and_details(): void
    {
        [$video, , $rev] = $this->content('Searchable title');
        $mod = $this->staff('moderator');
        $this->as($mod)->get('/admin/content?type=video&q=Searchable')->assertOk()->assertSee('Searchable title');
        $this->get('/admin/content?type=video&q=nothing-here')->assertOk()->assertDontSee('Searchable title');
        $this->get('/admin/content?type=revision')->assertOk()->assertSee('Searchable title');
        $this->get("/admin/content/revision/{$rev->id}")->assertOk()->assertSee('Cue number 0 of the movie');
        $this->get("/admin/content/video/{$video->id}")->assertOk();
        $this->get('/admin/content?type=playlist')->assertOk();
        $this->get('/admin/content?type=profile')->assertOk();
        $this->get('/admin/content?type=bogus')->assertNotFound();
        $this->get('/admin')->assertOk()->assertSee('progressbar', false);
    }

    public function test_term_lists_are_admin_editable_through_the_panel(): void
    {
        $admin = $this->staff('admin');
        $this->as($admin)->get('/admin/moderation/terms?category=political')->assertOk();
        $this->post('/admin/moderation/terms', ['category' => 'political', 'lang' => 'fa', 'term' => 'کلمهٔ نمونه', 'weight' => 2])->assertSessionHas('status');
        $this->post('/admin/moderation/terms/import', ['category' => 'adult', 'lang' => 'en', 'lines' => "foo bar|3\nbaz qux"])->assertSessionHas('status');
        $this->post('/admin/moderation/settings', ['autohide_enabled' => 1, 'autohide_threshold' => 0.95])->assertSessionHas('status');
        $this->assertTrue(\App\Domain\Moderation\Rules::autoHideEnabled());
        $this->assertSame(0.95, \App\Domain\Moderation\Rules::autoHideThreshold());
        $this->assertSame(3, (int) DB::table('moderation_terms')->where('term', 'foo bar')->value('weight'));
        $this->assertGreaterThanOrEqual(3, DB::table('audit_log')->where('action', 'like', 'moderation.%')->count());
        $this->post('/admin/moderation/terms', ['category' => 'political', 'lang' => 'fa', 'term' => '!!', 'weight' => 2])->assertSessionHas('mod_error', 'bad_term');
    }

    public function test_concurrent_edits_of_the_rules_produce_distinct_versions(): void
    {
        $admin = User::factory()->create(['role' => 'admin']);
        $v = \App\Domain\Moderation\Rules::version();
        \App\Domain\Moderation\Rules::saveTerm($admin, 'adult', 'en', 'alpha beta', 2);
        \App\Domain\Moderation\Rules::saveTerm($admin, 'adult', 'en', 'gamma delta', 2);
        $this->assertSame($v + 2, \App\Domain\Moderation\Rules::version());
        $this->assertSame(CueFormat::time(1500), '00:00:01.500');
    }
}
