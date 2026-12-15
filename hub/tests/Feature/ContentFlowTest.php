<?php

namespace Tests\Feature;

use App\Domain\Content\BlobStore;
use App\Domain\Content\Counters;
use App\Domain\Content\CueFormat;
use App\Domain\Content\InvalidContent;
use App\Domain\Content\RevisionReader;
use App\Domain\Content\RevisionService;
use App\Domain\Content\SubtitleParser;
use App\Domain\Content\VoteService;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use App\Support\Bin;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class ContentFlowTest extends TestCase
{
    use RefreshDatabase;

    private function vtt(int $n = 40, string $suffix = ''): string
    {
        $s = "WEBVTT\n";
        foreach (range(0, $n - 1) as $i) {
            $s .= sprintf("\n00:%02d:%02d.000 --> 00:%02d:%02d.800\nCue number %d of the movie%s\n", intdiv($i * 3, 60), ($i * 3) % 60, intdiv($i * 3 + 2, 60), ($i * 3 + 2) % 60, $i, $i === 5 ? $suffix : '');
        }

        return $s;
    }

    private function track(int $kind = Track::SUBTITLE): Track
    {
        $video = Video::query()->create(['title' => 'Demo']);

        return Track::query()->create(['video_id' => $video->id, 'language' => 'fa', 'kind' => $kind]);
    }

    public function test_identical_uploads_dedupe_even_when_formatting_differs(): void
    {
        $track = $this->track();
        $svc = app(RevisionService::class);
        $user = User::factory()->create();
        $a = $svc->store($track, $user->id, $this->vtt());
        $b = $svc->store($track, $user->id, str_replace("\n", "\r\n", $this->vtt())."\r\n\r\n");
        $this->assertTrue($a['created']);
        $this->assertFalse($b['created']);
        $this->assertSame($a['revision']->id, $b['revision']->id);
        $this->assertSame(1, DB::table('blobs')->count());
    }

    public function test_blob_is_shared_and_reference_counted_across_tracks(): void
    {
        $blobs = app(BlobStore::class);
        $sha = $blobs->put('hello hello hello hello');
        $blobs->put('hello hello hello hello');
        $this->assertSame(2, (int) DB::table('blobs')->value('refs'));
        $blobs->release($sha);
        $blobs->release($sha);
        $this->assertSame(0, $blobs->purgeOrphans(0));      // grace period not over yet is checked with hours; 0 = now
        $this->assertSame('hello hello hello hello', $blobs->get($sha));
    }

    public function test_orphans_are_purged_after_the_grace_period(): void
    {
        $blobs = app(BlobStore::class);
        $sha = $blobs->put('orphan me');
        $blobs->release($sha);
        $this->assertSame(0, $blobs->purgeOrphans(24));
        DB::table('blobs')->update(['orphaned_at' => now()->subDays(2)]);
        $this->assertSame(1, $blobs->purgeOrphans(24));
    }

    public function test_fork_is_stored_as_a_patch_and_reconstructs_exactly(): void
    {
        $track = $this->track();
        $svc = app(RevisionService::class);
        $root = $svc->store($track, null, $this->vtt(200))['revision'];
        $fork = $svc->store($track, null, $this->vtt(200, ' (fixed)'), $root->id)['revision'];
        $this->assertTrue($root->is_snapshot);
        $this->assertFalse($fork->is_snapshot);
        $this->assertSame($root->id, $fork->parent_id);
        $payload = DB::table('blobs')->where('sha256', Bin::w(Bin::r($fork->blob_sha)))->value('original_size');
        $this->assertLessThan($fork->size * 0.1, (int) $payload);
        $reader = app(RevisionReader::class);
        $this->assertStringContainsString('(fixed)', $reader->fullText($fork));
        $this->assertSame(CueFormat::toVtt(SubtitleParser::parse($this->vtt(200, ' (fixed)'))), $reader->fullText($fork));
    }

    public function test_snapshot_cadence_bounds_the_chain_and_every_generation_round_trips(): void
    {
        config(['hub.content.snapshot_every' => 4]);
        $track = $this->track();
        $svc = app(RevisionService::class);
        $parent = $svc->store($track, null, $this->vtt(120))['revision'];
        $depths = [$parent->depth];
        $expected = [];
        for ($g = 1; $g <= 10; $g++) {
            $text = $this->vtt(120, " g$g");
            $parent = $svc->store($track, null, $text, $parent->id)['revision'];
            $depths[] = $parent->depth;
            $expected[$parent->id] = $text;
        }
        $this->assertSame([0, 1, 2, 3, 0, 1, 2, 3, 0, 1, 2], $depths);
        $reader = app(RevisionReader::class);
        foreach ($expected as $id => $text) {
            $this->assertSame(CueFormat::toVtt(SubtitleParser::parse($text)), $reader->fullText(Revision::query()->findOrFail($id)));
        }
    }

    public function test_a_big_change_falls_back_to_a_snapshot(): void
    {
        $track = $this->track();
        $svc = app(RevisionService::class);
        $root = $svc->store($track, null, $this->vtt(30))['revision'];
        $other = str_replace('Cue number', 'Totally different', $this->vtt(30));
        $child = $svc->store($track, null, $other, $root->id)['revision'];
        $this->assertTrue($child->is_snapshot);
    }

    public function test_default_cache_blob_matches_and_parent_must_belong_to_track(): void
    {
        $track = $this->track();
        $svc = app(RevisionService::class);
        $root = $svc->store($track, null, $this->vtt())['revision'];
        $track->refresh();
        $this->assertSame($root->id, $track->default_revision_id);
        $this->assertNotNull($track->cache_blob);
        $this->assertTrue(Video::query()->find($track->video_id)->has_subtitle);
        $this->expectException(InvalidContent::class);
        $svc->store($this->track(), null, $this->vtt(), $root->id);
    }

    public function test_votes_update_in_place_and_wilson_picks_the_default(): void
    {
        config(['hub.content.min_votes' => 2]);
        $track = $this->track();
        $author = User::factory()->create();
        $svc = app(RevisionService::class);
        $votes = app(VoteService::class);
        $root = $svc->store($track, null, $this->vtt())['revision'];
        $fork = $svc->store($track, $author->id, $this->vtt(40, ' better'), $root->id)['revision'];
        [$a, $b, $c] = User::factory()->count(3)->create()->all();

        $votes->vote($fork->id, $a, 5);
        $track->refresh();
        $this->assertSame($root->id, $track->default_revision_id, 'below the minimum number of votes the original stays');
        $votes->vote($fork->id, $b, 4);
        $track->refresh();
        $this->assertSame($fork->id, $track->default_revision_id);

        $votes->vote($fork->id, $b, 1);                         // updating replaces, never duplicates
        $this->assertSame(2, DB::table('votes')->where('revision_id', $fork->id)->count());
        $this->assertSame(6, (int) DB::table('revisions')->where('id', $fork->id)->value('stars_sum'));

        $votes->vote($root->id, $a, 5);
        $votes->vote($root->id, $c, 5);
        $track->refresh();
        $this->assertSame($root->id, $track->default_revision_id, 'a better rated revision takes over');
    }

    public function test_cannot_vote_own_revision_or_out_of_range(): void
    {
        $track = $this->track();
        $u = User::factory()->create();
        $rev = app(RevisionService::class)->store($track, $u->id, $this->vtt())['revision'];
        $this->expectException(InvalidContent::class);
        app(VoteService::class)->vote($rev->id, $u, 5);
    }

    public function test_stars_must_be_1_to_5(): void
    {
        $this->expectException(InvalidContent::class);
        app(VoteService::class)->vote(1, User::factory()->create(), 6);
    }

    public function test_reputation_is_idempotent_and_capped_per_day(): void
    {
        config(['hub.reputation.daily_cap' => 12, 'hub.reputation.upload' => 5]);
        $track = $this->track();
        $u = User::factory()->create();
        $svc = app(RevisionService::class);
        $svc->store($track, $u->id, $this->vtt(10));
        $svc->store($track, $u->id, $this->vtt(11));
        $svc->store($track, $u->id, $this->vtt(12));
        $svc->store($track, $u->id, $this->vtt(12));      // duplicate: no extra points
        $this->assertSame(12, $u->refresh()->reputation);
    }

    public function test_counters_upsert_into_one_row_and_roll_up(): void
    {
        $c = app(Counters::class);
        $c->hit(7, Counters::DOWNLOAD);
        $c->hit(7, Counters::DOWNLOAD);
        $c->hit(7, Counters::DOWNLOAD, 3);
        $this->assertSame(1, DB::table('daily_counters')->count());
        $this->assertSame(5, (int) DB::table('daily_counters')->value('count'));
        DB::table('daily_counters')->update(['day' => now()->subDays(40)->toDateString()]);
        $this->assertSame(1, $c->rollup(30));
        $this->assertSame(5, (int) DB::table('video_stats')->where('video_id', 7)->value('downloads'));
    }

    public function test_pruning_never_removes_a_default_or_voted_revision(): void
    {
        $track = $this->track();
        $svc = app(RevisionService::class);
        $root = $svc->store($track, null, $this->vtt())['revision'];
        $leaf = $svc->store($track, null, $this->vtt(40, ' x'), $root->id)['revision'];
        $this->assertFalse($svc->pruneLeaf($root->refresh()));
        $this->assertFalse($svc->pruneLeaf($leaf->refresh()) === false);
        $this->assertSame(1, DB::table('revisions')->count());
    }

    public function test_summary_track_is_stored_as_text_snapshot(): void
    {
        $track = $this->track(Track::SUMMARY);
        $rev = app(RevisionService::class)->store($track, null, "# خلاصه\n- نکته [01:20]\n")['revision'];
        $this->assertTrue($rev->is_snapshot);
        $this->assertSame("# خلاصه\n- نکته [01:20]\n", app(RevisionReader::class)->fullText($rev));
        $this->assertTrue(Video::query()->find($track->video_id)->has_summary);
    }
}
