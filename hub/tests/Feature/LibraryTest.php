<?php

namespace Tests\Feature;

use App\Domain\Library\LibraryQuotaExceeded;
use App\Domain\Library\LibraryService;
use App\Domain\Sync\Hlc;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Laravel\Sanctum\Sanctum;
use Tests\TestCase;

/** The private library: a user's own subtitle tracks per YouTube video, synced between their devices. */
class LibraryTest extends TestCase
{
    use RefreshDatabase;

    private const VTT = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nسلام دنیا\n\n00:00:04.000 --> 00:00:05.500\nHello\n";

    private function hlc(int $offsetMs = 0, int $counter = 0): string
    {
        return Hlc::format((int) (microtime(true) * 1000) + $offsetMs, $counter);
    }

    private function svc(): LibraryService
    {
        return app(LibraryService::class);
    }

    private function video(string $title = 'Intro'): array
    {
        return ['title' => $title, 'channel' => 'Chan', 'duration_s' => 612, 'thumbnail_url' => 'https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg',
            'languages' => ['en', 'fa'], 'active' => ['fa' => 'main'], 'position_s' => 12.5, 'watched' => false];
    }

    public function test_video_is_last_writer_wins_duplicate_safe_and_stale_is_reported(): void
    {
        $u = User::factory()->create();
        $new = $this->hlc(-1000);
        $old = $this->hlc(-5000);
        $a = $this->svc()->putVideo($u->id, 'dQw4w9WgXcQ', 'phone', $new, false, $this->video('new'));
        $this->assertSame('accepted', $a['result']);
        $dup = $this->svc()->putVideo($u->id, 'dQw4w9WgXcQ', 'phone', $new, false, $this->video('retry'));   // a retry changes nothing
        $this->assertSame('duplicate', $dup['result']);
        $stale = $this->svc()->putVideo($u->id, 'dQw4w9WgXcQ', 'laptop', $old, false, $this->video('old'));
        $this->assertSame('stale', $stale['result']);
        $this->assertSame($new, $stale['hlc']);                                                            // the winner is reported
        $this->assertSame('new', $this->svc()->pull($u->id, 0, 10)['items'][0]['video']['title']);
    }

    public function test_equal_hlc_is_broken_by_device_id_in_any_arrival_order(): void
    {
        foreach ([['a', 'b'], ['b', 'a']] as $order) {
            $u = User::factory()->create();
            $hlc = $this->hlc(-2000);
            foreach ($order as $dev) {
                $this->svc()->putVideo($u->id, 'vid12345678', $dev, $hlc, false, $this->video($dev));
            }
            $this->assertSame('b', $this->svc()->pull($u->id, 0, 10)['items'][0]['video']['title']);
        }
    }

    public function test_track_roundtrip_canonicalises_content_and_creates_a_stub_video(): void
    {
        $u = User::factory()->create();
        $srt = "1\n00:00:01,000 --> 00:00:02,000\n<i>Hi</i>\n";
        $r = $this->svc()->putTrack($u->id, 'dQw4w9WgXcQ', 'en', 'main', 'laptop', $this->hlc(-100), false, $srt, ['model' => 'whisper', 'provider' => 'local']);
        $this->assertSame('accepted', $r['result']);
        $this->assertGreaterThan(0, $r['size']);
        $t = $this->svc()->track($u->id, 'dQw4w9WgXcQ', 'en', 'main');
        $this->assertSame("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n", $t['vtt']);
        $item = $this->svc()->pull($u->id, 0, 10)['items'][0];
        $this->assertNull($item['video']['title']);                                                        // stub: metadata not written yet
        $this->assertSame('whisper', $item['tracks'][0]['meta']['model']);
        $this->assertSame($r['size'], $item['tracks'][0]['size']);
    }

    public function test_track_lww_stale_duplicate_and_tombstone_with_a_late_older_write(): void
    {
        $u = User::factory()->create();
        $s = $this->svc();
        $t1 = $this->hlc(-3000);
        $t2 = $this->hlc(-1000);
        $this->assertSame('accepted', $s->putTrack($u->id, 'vid12345678', 'fa', 'main', 'd1', $t1, false, self::VTT, [])['result']);
        $this->assertSame('duplicate', $s->putTrack($u->id, 'vid12345678', 'fa', 'main', 'd1', $t1, false, self::VTT, [])['result']);
        $this->assertSame('accepted', $s->putTrack($u->id, 'vid12345678', 'fa', 'main', 'd2', $t2, true, null, [])['result']);   // delete
        $this->assertNull($s->track($u->id, 'vid12345678', 'fa', 'main'));
        $late = $s->putTrack($u->id, 'vid12345678', 'fa', 'main', 'd1', $this->hlc(-2000), false, self::VTT, []);                // older edit arrives late
        $this->assertSame('stale', $late['result']);
        $this->assertNull($s->track($u->id, 'vid12345678', 'fa', 'main'));
        $this->assertTrue($s->pull($u->id, 0, 10)['items'][0]['tracks'][0]['deleted']);
    }

    public function test_deleting_a_video_tombstones_older_tracks_but_not_newer_ones(): void
    {
        $u = User::factory()->create();
        $s = $this->svc();
        $s->putTrack($u->id, 'vid12345678', 'en', 'a', 'd', $this->hlc(-5000), false, self::VTT, []);
        $s->putTrack($u->id, 'vid12345678', 'fa', 'a', 'd', $this->hlc(-1000), false, self::VTT, []);
        $s->putVideo($u->id, 'vid12345678', 'd', $this->hlc(-3000), true, null);
        $this->assertNull($s->track($u->id, 'vid12345678', 'en', 'a'));
        $this->assertNotNull($s->track($u->id, 'vid12345678', 'fa', 'a'));                                  // written after the deletion
        $this->assertSame(0, (int) DB::table('private_tracks')->where('lang', 'en')->value('size'));
        // a track older than the tombstone is refused outright
        $this->assertSame('stale', $s->putTrack($u->id, 'vid12345678', 'de', 'a', 'd', $this->hlc(-4000), false, self::VTT, [])['result']);
    }

    public function test_pull_pages_by_server_seq_and_new_writes_bump_the_video(): void
    {
        $u = User::factory()->create();
        $s = $this->svc();
        foreach (range(1, 5) as $i) {
            $s->putVideo($u->id, 'video0000'.$i, 'd', $this->hlc(-1000 + $i), false, $this->video("v$i"));
        }
        $seen = [];
        $cursor = 0;
        do {
            $page = $s->pull($u->id, $cursor, 2);
            foreach ($page['items'] as $i) {
                $seen[] = $i['yt_id'];
            }
            $cursor = $page['cursor'];
        } while ($page['has_more']);
        $this->assertCount(5, $seen);
        $this->assertSame(5, $cursor);
        $s->putTrack($u->id, 'video00002', 'fa', 'main', 'd', $this->hlc(), false, self::VTT, []);           // track write bumps its video
        $next = $s->pull($u->id, 5, 10);
        $this->assertSame(['video00002'], array_column($next['items'], 'yt_id'));
        $this->assertSame(6, $next['cursor']);
        $this->assertSame(6, DB::table('sync_counters')->where('user_id', $u->id)->value('seq'));
    }

    public function test_quota_is_enforced_and_freed_by_deleting(): void
    {
        config(['hub.library.quota_bytes' => 1500]);
        $u = User::factory()->create();
        $s = $this->svc();
        $big = "WEBVTT\n\n";
        foreach (range(1, 59) as $i) {
            $big .= sprintf("00:00:%02d.000 --> 00:00:%02d.500\n%s\n\n", $i, $i, md5((string) $i));
        }
        $this->assertSame('accepted', $s->putTrack($u->id, 'vid12345678', 'en', 'a', 'd', $this->hlc(-30), false, self::VTT, [])['result']);
        try {
            $s->putTrack($u->id, 'vid12345678', 'en', 'b', 'd', $this->hlc(-20), false, $big, []);
            $this->fail('quota not enforced');
        } catch (LibraryQuotaExceeded) {
        }
        $this->assertSame(1, DB::table('private_tracks')->count());                                         // nothing half-written
        $s->putVideo($u->id, 'vid12345678', 'd', $this->hlc(-10), true, null);                              // deleting frees the space
        $this->assertSame(0, (int) DB::table('sync_counters')->where('user_id', $u->id)->value('library_bytes'));
        $this->assertSame('accepted', $s->putTrack($u->id, 'other123456', 'en', 'b', 'd', $this->hlc(-5), false, self::VTT, [])['result']);
    }

    public function test_compaction_purges_old_tombstones_and_demands_a_full_resync(): void
    {
        $u = User::factory()->create();
        $s = $this->svc();
        $s->putTrack($u->id, 'vid12345678', 'en', 'main', 'd', $this->hlc(-3000), false, self::VTT, []);
        $s->putVideo($u->id, 'vid12345678', 'd', $this->hlc(-2000), true, null);
        $s->putVideo($u->id, 'other123456', 'd', $this->hlc(-1000), false, $this->video());
        DB::table('private_videos')->where('yt_id', 'vid12345678')->update(['updated_at' => now()->subDays(100)]);
        DB::table('private_tracks')->update(['updated_at' => now()->subDays(100)]);
        $this->assertSame(2, $s->compactTombstones());
        $this->assertTrue($s->pull($u->id, 1, 10)['full_resync_required']);
        $full = $s->pull($u->id, 0, 10);
        $this->assertFalse($full['full_resync_required']);
        $this->assertSame(['other123456'], array_column($full['items'], 'yt_id'));
    }

    public function test_http_contract_auth_validation_etag_gzip_and_owner_isolation(): void
    {
        $base = '/api/v1/me/library';
        $this->getJson($base)->assertStatus(401);
        $this->putJson($base.'/videos/dQw4w9WgXcQ', [])->assertStatus(401);
        $user = User::factory()->create();
        Sanctum::actingAs($user);
        $body = ['device_id' => 'dev-1', 'hlc' => $this->hlc(-100), 'video' => $this->video()];
        $this->putJson($base.'/videos/dQw4w9WgXcQ', $body)->assertOk()->assertJsonPath('result', 'accepted')->assertJsonPath('server_seq', 1);
        $this->putJson($base.'/videos/dQw4w9WgXcQ', $body)->assertOk()->assertJsonPath('result', 'duplicate');
        // validation
        $this->putJson($base.'/videos/dQw4w9WgXcQ', ['device_id' => 'x y', 'hlc' => 'nope'])->assertStatus(422);
        $bad = $body;
        $bad['video']['thumbnail_url'] = 'https://evil.example/x.jpg';
        $this->putJson($base.'/videos/dQw4w9WgXcQ', $bad)->assertStatus(422);
        $bad = $body;
        $bad['hlc'] = Hlc::format((int) (microtime(true) * 1000) + 3 * 86_400_000);
        $this->putJson($base.'/videos/dQw4w9WgXcQ', $bad)->assertStatus(422);
        $this->putJson($base.'/videos/bad!', $body)->assertStatus(404);
        // track upload: gzip body, meta secrets rejected, content required
        $track = ['device_id' => 'dev-1', 'hlc' => $this->hlc(-50), 'content' => self::VTT, 'meta' => ['model' => 'gemini', 'provider' => 'gemini', 'mode' => 'translate', 'cost' => 0.002]];
        $this->call('PUT', $base.'/videos/dQw4w9WgXcQ/tracks/fa/main', [], [], [], ['CONTENT_TYPE' => 'application/json', 'HTTP_CONTENT_ENCODING' => 'gzip', 'HTTP_ACCEPT' => 'application/json'], gzencode(json_encode($track)))
            ->assertOk()->assertJsonPath('result', 'accepted');
        $this->putJson($base.'/videos/dQw4w9WgXcQ/tracks/fa/other', ['meta' => ['api_key' => 'x']] + $track)->assertStatus(422);
        $this->putJson($base.'/videos/dQw4w9WgXcQ/tracks/fa/other', array_diff_key($track, ['content' => 1]))->assertStatus(422);
        $this->putJson($base.'/videos/dQw4w9WgXcQ/tracks/fa/other', ['content' => 'not a subtitle'] + $track)->assertStatus(422);
        $this->putJson($base.'/videos/dQw4w9WgXcQ/tracks/FA/main', $track)->assertStatus(404);
        // download with ETag
        $r = $this->get($base.'/videos/dQw4w9WgXcQ/tracks/fa/main')->assertOk();
        $this->assertStringStartsWith('text/vtt', $r->headers->get('Content-Type'));
        $this->assertSame('dev-1', $r->headers->get('X-Device-Id'));
        $this->assertStringContainsString('سلام دنیا', $r->getContent());
        $etag = $r->headers->get('ETag');
        $this->get($base.'/videos/dQw4w9WgXcQ/tracks/fa/main', ['If-None-Match' => $etag])->assertStatus(304);
        // list
        $list = $this->getJson($base.'?since=0&limit=5')->assertOk();
        $this->assertSame('dQw4w9WgXcQ', $list->json('items.0.yt_id'));
        $this->assertSame('fa', $list->json('items.0.tracks.0.lang'));
        $this->assertSame(['fa' => 'main'], $list->json('items.0.video.active'));
        $this->getJson($base.'?limit=999')->assertStatus(422);
        // another user sees nothing and cannot read or overwrite it
        Sanctum::actingAs(User::factory()->create());
        $this->getJson($base)->assertOk()->assertJsonPath('items', []);
        $this->get($base.'/videos/dQw4w9WgXcQ/tracks/fa/main')->assertStatus(404);
        $this->putJson($base.'/videos/dQw4w9WgXcQ', ['hlc' => $this->hlc(-10)] + $body)->assertJsonPath('server_seq', 1);   // its own row, own counter
        $this->assertSame(2, DB::table('private_videos')->count());
        $this->assertSame(1, DB::table('private_tracks')->count());
    }

    public function test_export_includes_the_library_and_account_deletion_removes_it(): void
    {
        $user = User::factory()->create();
        $other = User::factory()->create();
        $s = $this->svc();
        $s->putVideo($user->id, 'dQw4w9WgXcQ', 'd', $this->hlc(-100), false, $this->video('mine'));
        $s->putTrack($user->id, 'dQw4w9WgXcQ', 'fa', 'main', 'd', $this->hlc(-90), false, self::VTT, ['model' => 'm']);
        $s->putTrack($other->id, 'otherVideo1', 'fa', 'main', 'd', $this->hlc(-90), false, self::VTT, []);
        Sanctum::actingAs($user);
        $json = $this->get('/api/v1/me/export')->assertOk()->streamedContent();
        $data = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        $this->assertSame('mine', $data['library_videos'][0]['title']);
        $this->assertStringContainsString('Hello', $data['library_tracks'][0]['content']);
        $this->assertStringNotContainsString('otherVideo1', $json);
        $this->deleteJson('/api/v1/me', ['mode' => 'anonymise', 'confirm' => 'DELETE'])->assertStatus(204);
        $this->assertSame(0, DB::table('private_tracks')->where('user_id', $user->id)->count());
        $this->assertSame(0, DB::table('private_videos')->where('user_id', $user->id)->count());
        $this->assertSame(1, DB::table('private_tracks')->where('user_id', $other->id)->count());
    }
}
