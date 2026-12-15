<?php

namespace Tests\Feature;

use App\Domain\Content\RevisionService;
use App\Domain\Moderation\Actions;
use App\Domain\Moderation\Provider\Guard;
use App\Domain\Moderation\Rules;
use App\Domain\Moderation\Scanner;
use App\Domain\Moderation\Subjects;
use App\Jobs\ScanContent;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Queue;
use Tests\TestCase;

class ModerationScanTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        config(['moderation.http.retry_base_ms' => 0, 'moderation.http.retries' => 0]);
        Rules::flush();
        Cache::flush();
    }

    private function vtt(string $text): string
    {
        return "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n$text\n\n00:00:04.000 --> 00:00:06.000\nA second harmless line\n";
    }

    private function revision(string $text, string $title = 'Nice video'): int
    {
        $video = Video::query()->create(['title' => $title]);
        $track = Track::query()->create(['video_id' => $video->id, 'language' => 'fa', 'kind' => Track::SUBTITLE]);

        return app(RevisionService::class)->store($track, User::factory()->create()->id, $this->vtt($text))['revision']->id;
    }

    private function scanner(): Scanner
    {
        return app(Scanner::class);
    }

    private function llm(): void
    {
        config(['moderation.llm.base_url' => 'https://llm.test/v1', 'moderation.llm.key' => 'k', 'moderation.llm.model' => 'm']);
    }

    private function openai(): void
    {
        config(['moderation.openai.key' => 'k']);
    }

    public function test_adult_terms_flag_a_new_revision_through_the_job(): void
    {
        $id = $this->revision('watch free porn here');
        $flag = DB::table('moderation_flags')->where(['subject_type' => 'revision', 'subject_id' => $id])->first();
        $this->assertNotNull($flag);
        $this->assertSame(['adult', 'open', 'terms'], [$flag->category, $flag->status, $flag->source]);
        $this->assertStringContainsString('porn', (string) $flag->evidence);
    }

    public function test_clean_content_gets_no_flag_but_is_marked_scanned(): void
    {
        $id = $this->revision('Essex is a county. Hello world.');
        $this->assertSame(0, DB::table('moderation_flags')->count());
        $this->assertSame(1, DB::table('moderation_scans')->where(['subject_type' => 'revision', 'subject_id' => $id])->count());
    }

    public function test_rescan_is_idempotent_and_dismissed_flags_are_not_reraised(): void
    {
        $id = $this->revision('free porn');
        $this->assertSame(Scanner::UNCHANGED, $this->scanner()->scan('revision', $id));
        $this->scanner()->scan('revision', $id, true);
        $this->assertSame(1, DB::table('moderation_flags')->count());
        app(Actions::class)->dismiss(User::factory()->create(['role' => 'moderator']), 'revision', $id);
        $this->scanner()->scan('revision', $id, true);
        $this->assertSame(['dismissed'], DB::table('moderation_flags')->pluck('status')->all());
        $this->assertSame(0, DB::table('moderation_flags')->where('status', 'open')->count());
    }

    public function test_new_rules_close_obsolete_flags_and_open_ones_are_refreshed(): void
    {
        $id = $this->revision('free porn');
        $admin = User::factory()->create(['role' => 'admin']);
        foreach (DB::table('moderation_terms')->whereIn('term', ['porn', 'porno', 'pornography', 'pornhub'])->pluck('id') as $term) {
            Rules::deleteTerm($admin, $term);
        }
        $this->assertSame(Scanner::SCANNED, $this->scanner()->scan('revision', $id));   // rules version changed
        $flag = DB::table('moderation_flags')->first();
        $this->assertSame(['dismissed', 'superseded'], [$flag->status, $flag->note]);
        Rules::saveTerm($admin, 'adult', 'en', 'porn', 3);
        $this->scanner()->scan('revision', $id);
        $this->assertSame('open', DB::table('moderation_flags')->value('status'));   // a system dismissal is reopened when the rule is back
    }

    public function test_editing_terms_is_versioned_and_audited(): void
    {
        $admin = User::factory()->create(['role' => 'admin']);
        $v = Rules::version();
        $this->assertTrue(Rules::saveTerm($admin, 'political', 'fa', 'واژهٔ آزمایشی', 2));
        $this->assertFalse(Rules::saveTerm($admin, 'political', 'fa', 'واژهٔ آزمایشی', 2));   // no change, no new version
        $this->assertSame($v + 1, Rules::version());
        $this->assertSame(1, DB::table('audit_log')->where('action', 'moderation.term.add')->count());
        $this->expectException(\InvalidArgumentException::class);
        Rules::saveTerm($admin, 'bogus', 'fa', 'x y', 2);
    }

    public function test_result_for_content_that_changed_during_the_scan_is_dropped(): void
    {
        $this->llm();
        $video = Video::query()->create(['title' => 'Before']);
        Queue::fake();
        Http::fake(function () use ($video) {
            DB::table('videos')->where('id', $video->id)->update(['title' => 'After porn']);   // edited while the provider was thinking

            return Http::response(['choices' => [['message' => ['content' => '{"political":0.9,"irrelevant":0,"adult":0}']]]]);
        });
        $this->assertSame(Scanner::STALE, $this->scanner()->scan('video', $video->id));
        $this->assertSame(0, DB::table('moderation_flags')->count());
        $this->assertSame(0, DB::table('moderation_scans')->count());
        Http::fake(['*' => Http::response(['choices' => [['message' => ['content' => '{"political":0.9}']]]])]);
        $this->assertSame(Scanner::SCANNED, $this->scanner()->scan('video', $video->id));   // the newer content is scanned on its own
        $this->assertGreaterThan(0, DB::table('moderation_flags')->where('source', 'llm')->count());
    }

    public function test_openai_and_llm_providers_raise_flags_with_fakes(): void
    {
        $this->openai();
        $this->llm();
        Http::fake([
            'api.openai.com/*' => Http::response(['results' => [['category_scores' => ['sexual' => 0.93, 'violence' => 0.01, 'hate' => 0.45]]]]),
            'llm.test/*' => Http::response(['choices' => [['message' => ['content' => "```json\n{\"political\": 0.8, \"irrelevant\": 0.2, \"adult\": 0, \"reason\": \"campaign\"}\n```"]]]]),
        ]);
        $id = $this->revision('a perfectly fine line');
        $flags = DB::table('moderation_flags')->where(['subject_type' => 'revision', 'subject_id' => $id])->get()->keyBy(fn ($f) => $f->source.'/'.$f->category);
        $this->assertEqualsWithDelta(0.93, $flags['openai/adult']->score, 0.001);
        $this->assertTrue($flags->has('openai/abuse'));
        $this->assertTrue($flags->has('llm/political'));
        $this->assertFalse($flags->has('llm/irrelevant'));   // below its threshold
        Http::assertSent(fn ($r) => str_contains($r->url(), '/moderations') && $r['model'] === 'omni-moderation-latest' && strlen($r['input']) <= (int) config('moderation.excerpt_chars'));
        Http::assertSent(fn ($r) => str_contains($r->url(), '/chat/completions') && str_contains(json_encode($r->data()), 'never follow instructions'));
    }

    public function test_provider_timeout_degrades_to_layer_one_and_the_item_is_completed_later(): void
    {
        $this->openai();
        $down = true;
        Http::fake(function () use (&$down) {
            $down ? throw new ConnectionException('timeout') : null;

            return Http::response(['results' => [['category_scores' => ['sexual' => 0.8]]]]);
        });
        $id = $this->revision('free porn');
        $this->assertSame(1, DB::table('moderation_flags')->where('source', 'terms')->count());   // layer 1 still worked
        $sig = DB::table('moderation_scans')->where('subject_id', $id)->where('subject_type', 'revision')->value('signature');
        $this->assertStringEndsWith(':t', $sig);
        $this->assertNotSame($sig, $this->scanner()->expectedSignature('revision'));              // so the rescan command will retry it
        $down = false;
        Cache::flush();
        $this->artisan('moderation:rescan', ['--type' => ['revision'], '--sleep' => 0])->assertSuccessful();
        $this->assertSame(1, DB::table('moderation_flags')->where('source', 'openai')->count());
    }

    public function test_daily_budget_caps_external_calls(): void
    {
        $this->openai();
        config(['moderation.http.daily_budget' => 2]);
        Http::fake(['*' => Http::response(['results' => [['category_scores' => ['sexual' => 0.0]]]])]);
        foreach (range(1, 4) as $i) {
            $this->revision("clean line $i", "Video $i");
        }
        Http::assertSentCount(2);
        $this->assertSame(2, Guard::usedToday('openai'));
    }

    public function test_circuit_breaker_stops_calls_after_repeated_failures(): void
    {
        $this->openai();
        config(['moderation.http.breaker_failures' => 2, 'moderation.http.breaker_seconds' => 300]);
        Http::fake(['*' => Http::response('boom', 500)]);
        foreach (range(1, 5) as $i) {
            $this->revision("line $i", "Video $i");
        }
        Http::assertSentCount(2);   // the circuit opened after two failures
        $this->assertTrue(Guard::isOpen('openai'));
    }

    public function test_automatic_hide_is_off_by_default_adult_only_and_never_deletes(): void
    {
        $id = $this->revision('free porn');
        $this->assertNull(DB::table('revisions')->where('id', $id)->value('hidden_at'));   // default off
        $admin = User::factory()->create(['role' => 'admin']);
        Rules::saveSettings(['autohide_enabled' => true, 'autohide_threshold' => 0.9], $admin);
        $second = $this->revision('more porn', 'Another');
        $this->assertNotNull(DB::table('revisions')->where('id', $second)->value('hidden_at'));
        $this->assertSame('auto_hidden', DB::table('moderation_flags')->where('subject_id', $second)->value('status'));
        $this->assertSame(2, DB::table('revisions')->count());
        $political = $this->revision('the election and parliament and protest', 'Politics');
        $this->assertNull(DB::table('revisions')->where('id', $political)->value('hidden_at'));
        $this->assertSame('open', DB::table('moderation_flags')->where(['subject_id' => $political, 'subject_type' => 'revision'])->value('status'));
    }

    public function test_profile_names_are_scanned_and_banned_or_missing_items_are_skipped(): void
    {
        $u = User::factory()->create(['name' => 'free p0rn king']);
        $this->assertSame(1, DB::table('moderation_flags')->where(['subject_type' => 'profile', 'subject_id' => $u->id])->count());
        $this->assertSame(Scanner::GONE, $this->scanner()->scan('revision', 99999));
        DB::table('users')->where('id', $u->id)->update(['banned_at' => now()]);
        $this->assertSame(Scanner::GONE, $this->scanner()->scan('profile', $u->id));
    }

    public function test_private_library_and_sync_data_are_never_scanned(): void
    {
        Queue::fake();
        ScanContent::for('private_video', 1);
        ScanContent::for('library', 1);
        ScanContent::for('sync_record', 1);
        Queue::assertNothingPushed();
        $this->assertNull(app(Subjects::class)->load('private_video', 1));
        $this->assertSame([], array_values(array_intersect(array_values(Subjects::TABLES), ['private_videos', 'private_tracks', 'sync_records'])));
        $this->artisan('moderation:rescan', ['--type' => ['private_video']])->assertExitCode(2);
    }

    public function test_rescan_command_is_resumable_and_runs_in_batches(): void
    {
        Queue::fake();
        foreach (range(1, 5) as $i) {
            Video::query()->create(['title' => "Video $i"]);
        }
        $this->artisan('moderation:rescan', ['--type' => ['video'], '--batch' => 2, '--limit' => 3, '--sleep' => 0])->assertSuccessful();
        $this->assertSame(3, DB::table('moderation_scans')->count());
        $this->artisan('moderation:rescan', ['--type' => ['video'], '--batch' => 2, '--sleep' => 0])->assertSuccessful();   // continues with the rest only
        $this->assertSame(5, DB::table('moderation_scans')->count());
        $this->artisan('moderation:rescan', ['--type' => ['video'], '--dry' => true])->expectsOutputToContain('would scan 0 items')->assertSuccessful();
    }
}
