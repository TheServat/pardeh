<?php

namespace Tests\Feature;

use App\Domain\Account\AccountService;
use App\Domain\Content\PlaylistService;
use App\Domain\Content\RevisionReader;
use App\Domain\Content\RevisionService;
use App\Domain\Content\VoteService;
use App\Domain\Sync\Hlc;
use App\Domain\Sync\SyncService;
use App\Models\Device;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Laravel\Sanctum\Sanctum;
use Tests\TestCase;

/** Simulates devices that edit offline and sync later. */
class SyncTest extends TestCase
{
    use RefreshDatabase;

    private function ch(string $collection, string $id, ?array $data, string $hlc, bool $deleted = false): array
    {
        return ['collection' => $collection, 'record_id' => $id, 'data' => $data, 'hlc' => $hlc, 'deleted' => $deleted];
    }

    private function hlc(int $offsetMs = 0, int $counter = 0): string
    {
        return Hlc::format((int) (microtime(true) * 1000) + $offsetMs, $counter);
    }

    public function test_hlc_orders_and_breaks_ties_by_device(): void
    {
        $a = Hlc::format(1000, 0);
        $this->assertSame(Hlc::format(1000, 1), Hlc::next($a, 900));      // clock behind: counter advances
        $this->assertSame(Hlc::format(2000), Hlc::next($a, 2000));
        $this->assertTrue(Hlc::wins(Hlc::format(1000, 1), 'a', $a, 'z'));
        $this->assertTrue(Hlc::wins($a, 'b', $a, 'a'));
        $this->assertFalse(Hlc::wins($a, 'a', $a, 'a'));
        $this->assertFalse(Hlc::valid('abc'));
    }

    public function test_two_devices_converge_on_last_writer_wins_in_any_arrival_order(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $id = (string) Str::uuid();
        // Device A and B edit the same note offline; B's edit is later by HLC but arrives FIRST.
        $a = $this->ch('notes', $id, ['video_ref' => 'yt:1', 'text' => 'from A'], $this->hlc(-5000));
        $b = $this->ch('notes', $id, ['video_ref' => 'yt:1', 'text' => 'from B'], $this->hlc(-1000));
        $r1 = $sync->push($user->id, 'dev-b', [$b]);
        $this->assertCount(1, $r1['accepted']);
        $r2 = $sync->push($user->id, 'dev-a', [$a]);
        $this->assertSame('stale', $r2['rejected'][0]['reason']);
        $pull = $sync->pull($user->id, 0);
        $this->assertCount(1, $pull['changes']);
        $this->assertSame('from B', $pull['changes'][0]['data']['text']);
    }

    public function test_equal_hlc_is_broken_by_device_id_deterministically(): void
    {
        $sync = app(SyncService::class);
        $hlc = $this->hlc(-1000);
        foreach ([['a', 'b'], ['b', 'a']] as $n => $order) {
            $user = User::factory()->create();
            $id = (string) Str::uuid();
            foreach ($order as $dev) {
                $sync->push($user->id, $dev, [$this->ch('settings', $id, ['key' => 'ui.lang', 'value' => $dev], $hlc)]);
            }
            $this->assertSame('b', $sync->pull($user->id, 0)['changes'][0]['data']['value'], "order $n");
        }
    }

    public function test_known_words_set_semantics_add_then_remove_with_lww(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $id = (string) Str::uuid();   // the client derives the id from the word, so both devices address one record
        $sync->push($user->id, 'phone', [$this->ch('known_words', $id, ['word' => 'serendipity', 'known' => true], $this->hlc(-3000))]);
        $sync->push($user->id, 'laptop', [$this->ch('known_words', $id, ['word' => 'serendipity', 'known' => false], $this->hlc(-1000))]);
        $this->assertFalse($sync->pull($user->id, 0)['changes'][0]['data']['known']);
        // an older "known" arriving late must not resurrect it
        $r = $sync->push($user->id, 'phone', [$this->ch('known_words', $id, ['word' => 'serendipity', 'known' => true], $this->hlc(-2000))]);
        $this->assertSame('stale', $r['rejected'][0]['reason']);
    }

    public function test_review_log_is_a_union_of_events_and_cannot_be_deleted(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $e1 = (string) Str::uuid();
        $e2 = (string) Str::uuid();
        $ev = fn (string $card, int $at) => ['card_id' => $card, 'rating' => 3, 'reviewed_at' => $at];
        $sync->push($user->id, 'phone', [$this->ch('review_log', $e1, $ev('c1', 100), $this->hlc(-3000))]);
        $sync->push($user->id, 'laptop', [$this->ch('review_log', $e2, $ev('c1', 200), $this->hlc(-2000))]);
        $again = $sync->push($user->id, 'phone', [$this->ch('review_log', $e1, $ev('c1', 999), $this->hlc(-1000))]);   // redelivery with different content
        $this->assertTrue($again['accepted'][0]['duplicate']);
        $this->assertCount(2, $sync->pull($user->id, 0)['changes']);
        $this->assertSame(100, $sync->pull($user->id, 0)['changes'][0]['data']['reviewed_at']);
        $del = $sync->push($user->id, 'phone', [$this->ch('review_log', $e1, null, $this->hlc(), true)]);
        $this->assertSame('immutable', $del['rejected'][0]['reason']);
    }

    public function test_watch_time_is_per_day_and_device_never_a_shared_counter(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $day = '2026-12-10';
        $sync->push($user->id, 'phone', [$this->ch('watch_time', (string) Str::uuid(), ['day' => $day, 'seconds' => 600], $this->hlc(-2000))]);
        $sync->push($user->id, 'laptop', [$this->ch('watch_time', (string) Str::uuid(), ['day' => $day, 'seconds' => 900], $this->hlc(-1000))]);
        $total = array_sum(array_map(fn ($c) => $c['data']['seconds'], $sync->pull($user->id, 0)['changes']));
        $this->assertSame(1500, $total);
    }

    public function test_pull_pages_with_a_keyset_cursor_and_includes_tombstones(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $ids = [];
        $changes = [];
        foreach (range(1, 7) as $i) {
            $ids[$i] = (string) Str::uuid();
            $changes[] = $this->ch('bookmarks', $ids[$i], ['video_ref' => 'yt:'.$i, 'position_s' => $i], $this->hlc(-100000 + $i));
        }
        $this->assertSame(7, $sync->push($user->id, 'd', $changes)['cursor']);
        $sync->push($user->id, 'd', [$this->ch('bookmarks', $ids[3], null, $this->hlc(), true)]);
        $seen = [];
        $cursor = 0;
        do {
            $page = $sync->pull($user->id, $cursor, 3);
            foreach ($page['changes'] as $c) {
                $seen[$c['record_id']] = $c;
            }
            $cursor = $page['cursor'];
        } while ($page['has_more']);
        $this->assertCount(7, $seen);
        $this->assertTrue($seen[$ids[3]]['deleted']);
        $this->assertSame(8, $cursor);
        $this->assertSame([], $sync->pull($user->id, 8)['changes']);
    }

    public function test_concurrent_pushes_get_unique_increasing_sequence_numbers(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $r1 = $sync->push($user->id, 'a', [$this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'x', 'position_s' => 1], $this->hlc(-10))]);
        $r2 = $sync->push($user->id, 'b', [$this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'y', 'position_s' => 2], $this->hlc(-10))]);
        $this->assertSame(1, $r1['accepted'][0]['server_seq']);
        $this->assertSame(2, $r2['accepted'][0]['server_seq']);
        $this->assertSame(2, (int) DB::table('sync_counters')->where('user_id', $user->id)->value('seq'));
    }

    public function test_validation_limits_and_secrets_are_rejected_per_item(): void
    {
        config(['hub.sync.max_record_bytes' => 300, 'hub.sync.quota_bytes' => 2000]);
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $good = $this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'yt:1', 'position_s' => 5], $this->hlc(-10));
        $r = $sync->push($user->id, 'd', [
            $good,
            $this->ch('nope', (string) Str::uuid(), ['a' => 1], $this->hlc(-10)),
            $this->ch('bookmarks', 'not-a-uuid', ['video_ref' => 'a', 'position_s' => 1], $this->hlc(-10)),
            $this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'a', 'position_s' => -1], $this->hlc(-10)),
            $this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'a', 'position_s' => 1], 'garbage'),
            $this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'a', 'position_s' => 1], $this->hlc(+3 * 86400000)),
            $this->ch('notes', (string) Str::uuid(), ['video_ref' => 'a', 'text' => str_repeat('x', 400)], $this->hlc(-10)),
            $this->ch('settings', (string) Str::uuid(), ['key' => 'openrouter_api_key', 'value' => 'sk-secret'], $this->hlc(-10)),
            $this->ch('settings', (string) Str::uuid(), ['key' => 'ui.lang', 'value' => 'fa', 'cookies' => 'x'], $this->hlc(-10)),
        ]);
        $this->assertCount(1, $r['accepted']);
        $this->assertSame(['unknown_collection', 'invalid', 'invalid', 'invalid_hlc', 'invalid_hlc', 'too_large', 'invalid', 'invalid'], array_column($r['rejected'], 'reason'));
        $this->assertSame('secrets must not be synced', $r['rejected'][6]['detail']);
    }

    public function test_quota_gives_a_clear_error(): void
    {
        config(['hub.sync.quota_bytes' => 120]);
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $out = [];
        foreach (range(1, 6) as $i) {
            $out[] = $sync->push($user->id, 'd', [$this->ch('notes', (string) Str::uuid(), ['video_ref' => 'v'.$i, 'text' => Str::random(40)], $this->hlc(-10))]);
        }
        $reasons = array_merge(...array_map(fn ($r) => array_column($r['rejected'], 'reason'), $out));
        $this->assertContains('quota_exceeded', $reasons);
        $this->assertStringContainsString('full', collect($out)->pluck('rejected')->flatten(1)->firstWhere('reason', 'quota_exceeded')['detail']);
    }

    public function test_old_tombstones_are_compacted_and_stale_cursors_must_resync(): void
    {
        $user = User::factory()->create();
        $sync = app(SyncService::class);
        $id = (string) Str::uuid();
        $sync->push($user->id, 'd', [$this->ch('bookmarks', $id, ['video_ref' => 'a', 'position_s' => 1], $this->hlc(-10000))]);
        $sync->push($user->id, 'd', [$this->ch('bookmarks', $id, null, $this->hlc(-5000), true)]);        // seq 2 tombstone
        $sync->push($user->id, 'd', [$this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'b', 'position_s' => 1], $this->hlc(-1000))]);   // seq 3
        DB::table('sync_records')->where('deleted', true)->update(['updated_at' => now()->subDays(100)]);
        $this->assertSame(1, $sync->compactTombstones());
        $this->assertTrue($sync->pull($user->id, 1)['full_resync_required']);           // saw seq 1, missed the purged tombstone
        $this->assertFalse($sync->pull($user->id, 2)['full_resync_required']);
        $full = $sync->pull($user->id, 0);
        $this->assertFalse($full['full_resync_required']);
        $this->assertCount(1, $full['changes']);
    }

    public function test_http_push_pull_requires_auth_and_supports_gzip_and_idempotency(): void
    {
        $this->postJson('/api/v1/sync/push', [])->assertStatus(401);
        $this->getJson('/api/v1/sync/pull')->assertStatus(401);
        $user = User::factory()->create();
        Sanctum::actingAs($user);
        $body = ['device_id' => 'dev-1', 'changes' => [$this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'yt:1', 'position_s' => 3], $this->hlc(-10))]];
        $key = ['Idempotency-Key' => 'k1'];
        $this->postJson('/api/v1/sync/push', $body, $key)->assertOk()->assertJsonPath('cursor', 1);
        $this->postJson('/api/v1/sync/push', $body, $key)->assertOk()->assertHeader('Idempotent-Replayed', 'true');
        // gzip request body
        $body2 = ['device_id' => 'dev-1', 'changes' => [$this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'yt:2', 'position_s' => 4], $this->hlc(-10))]];
        $this->call('POST', '/api/v1/sync/push', [], [], [], ['CONTENT_TYPE' => 'application/json', 'HTTP_CONTENT_ENCODING' => 'gzip', 'HTTP_IDEMPOTENCY_KEY' => 'k2', 'HTTP_ACCEPT' => 'application/json'], gzencode(json_encode($body2)))
            ->assertOk()->assertJsonPath('cursor', 2);
        $this->call('POST', '/api/v1/sync/push', [], [], [], ['CONTENT_TYPE' => 'application/json', 'HTTP_CONTENT_ENCODING' => 'gzip', 'HTTP_IDEMPOTENCY_KEY' => 'k3', 'HTTP_ACCEPT' => 'application/json'], 'not gzip')->assertStatus(400);
        $pull = $this->getJson('/api/v1/sync/pull?since=0&limit=1')->assertOk();
        $this->assertTrue($pull->json('has_more'));
        $this->assertStringContainsString('no-store', $pull->headers->get('Cache-Control'));
        $this->getJson('/api/v1/sync/pull?limit=9999')->assertStatus(422);
        $this->getJson('/api/v1/sync/status')->assertOk()->assertJsonPath('cursor', 2);
        $this->postJson('/api/v1/sync/push', ['device_id' => 'x', 'changes' => []], ['Idempotency-Key' => 'k4'])->assertStatus(422);
        // users never see each other's data
        Sanctum::actingAs(User::factory()->create());
        $this->getJson('/api/v1/sync/pull')->assertOk()->assertJsonPath('changes', []);
    }

    public function test_push_marks_the_device_as_synced(): void
    {
        $user = User::factory()->create();
        $token = $user->createToken('x');
        $device = Device::query()->create(['user_id' => $user->id, 'token_id' => $token->accessToken->id, 'name' => 'Laptop', 'platform' => 'linux']);
        $this->withHeader('Authorization', 'Bearer '.$token->plainTextToken)->postJson('/api/v1/sync/push', ['device_id' => 'd', 'changes' => [$this->ch('bookmarks', (string) Str::uuid(), ['video_ref' => 'a', 'position_s' => 1], $this->hlc(-10))]], ['Idempotency-Key' => 'p1'])->assertOk();
        $this->assertNotNull($device->refresh()->last_sync_at);
    }

    public function test_export_contains_all_user_data_and_deletion_removes_it(): void
    {
        $user = User::factory()->create();
        $other = User::factory()->create();
        $sync = app(SyncService::class);
        $sync->push($user->id, 'd', [$this->ch('notes', (string) Str::uuid(), ['video_ref' => 'a', 'text' => 'secret note'], $this->hlc(-10))]);
        $sync->push($other->id, 'd', [$this->ch('notes', (string) Str::uuid(), ['video_ref' => 'a', 'text' => 'other note'], $this->hlc(-10))]);
        Sanctum::actingAs($user);
        $json = $this->get('/api/v1/me/export')->assertOk()->streamedContent();
        $data = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        $this->assertSame($user->email, $data['profile']['email']);
        $this->assertSame('secret note', $data['sync_records'][0]['data']['text']);
        $this->assertStringNotContainsString('other note', $json);

        $this->deleteJson('/api/v1/me', ['mode' => 'delete'])->assertStatus(422);
        $this->deleteJson('/api/v1/me', ['mode' => 'delete', 'confirm' => 'DELETE'])->assertNoContent();
        $this->assertNull(User::query()->find($user->id));
        $this->assertSame(0, DB::table('sync_records')->where('user_id', $user->id)->count());
        $this->assertSame(1, DB::table('sync_records')->where('user_id', $other->id)->count());
    }

    public function test_account_deletion_modes_for_public_contributions(): void
    {
        $make = function (User $u) {
            $video = Video::query()->create(['title' => 'V']);
            $track = Track::query()->create(['video_id' => $video->id, 'language' => 'fa', 'kind' => 1]);
            $svc = app(RevisionService::class);
            $vtt = fn (string $t) => "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n$t\n";
            $root = $svc->store($track, $u->id, $vtt('root'))['revision'];
            $leaf = $svc->store($track, $u->id, $vtt('leaf'), $root->id)['revision'];

            return [$track, $root, $leaf];
        };
        $bob = User::factory()->create();
        [$track, $root, $leaf] = $make($bob);
        $carol = User::factory()->create();
        $forkOfRoot = app(RevisionService::class)->store($track, $carol->id, "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\ncarol\n", $root->id)['revision'];
        app(VoteService::class)->vote($leaf->id, $carol, 5);
        $voter = User::factory()->create();
        app(VoteService::class)->vote($forkOfRoot->id, $voter, 4);
        $pl = app(PlaylistService::class)->publish($bob, 'List', null, [['title' => 'x']]);

        app(AccountService::class)->delete($voter, AccountService::DELETE);
        $this->assertSame(0, (int) DB::table('revisions')->where('id', $forkOfRoot->id)->value('stars_count'));   // vote retracted

        app(AccountService::class)->delete($bob, AccountService::DELETE);
        $this->assertNull(DB::table('playlists')->where('id', $pl->id)->first());
        $this->assertNotNull(DB::table('revisions')->where('id', $root->id)->first(), 'a revision with forks by others is kept');
        $this->assertNull(DB::table('revisions')->where('id', $root->id)->value('user_id'), '... but anonymised');
        $this->assertNotNull(DB::table('revisions')->where('id', $forkOfRoot->id)->first());
        $this->assertNotNull(DB::table('revisions')->where('id', $leaf->id)->first(), 'a voted leaf is kept and anonymised');
        $this->assertNull(DB::table('revisions')->where('id', $leaf->id)->value('user_id'));
        // the chain still reconstructs
        $this->assertStringContainsString('carol', app(RevisionReader::class)->fullText(Revision::query()->findOrFail($forkOfRoot->id)));

        [, , $leaf2] = $make($carol);
        $pl2 = app(PlaylistService::class)->publish($carol, 'Mine', null, [['title' => 'y']]);
        app(AccountService::class)->delete($carol, AccountService::ANONYMISE);
        $this->assertNotNull(DB::table('playlists')->where('id', $pl2->id)->first(), 'anonymise keeps the playlist');
        $this->assertNotSame($carol->id, (int) DB::table('playlists')->where('id', $pl2->id)->value('user_id'));
        $this->assertNull(DB::table('revisions')->where('id', $leaf2->id)->value('user_id'));
    }
}
