<?php

namespace Tests\Feature;

use App\Models\Device;
use App\Models\Revision;
use App\Models\User;
use App\Models\Video;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Laravel\Sanctum\Sanctum;
use Symfony\Component\Yaml\Yaml;
use Tests\TestCase;

class ApiTest extends TestCase
{
    use RefreshDatabase;

    private const VTT = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nسلام دنیا\n\n00:00:04.000 --> 00:00:06.000\nخداحافظ\n";

    /** @return array<string, mixed> */
    private function upload(array $over = []): array
    {
        return array_replace_recursive([
            'video' => ['title' => 'Intro', 'urls' => ['https://youtu.be/dQw4w9WgXcQ'], 'oshash' => '0123456789abcdef', 'duration_s' => 600],
            'kind' => 'subtitle', 'language' => 'fa', 'content' => self::VTT, 'meta' => ['model' => 'gpt', 'provider' => 'openai', 'mode' => 'translate', 'cost' => 0.01],
        ], $over);
    }

    private function key(): array
    {
        return ['Idempotency-Key' => bin2hex(random_bytes(8))];
    }

    public function test_writes_require_a_token_and_return_problem_json(): void
    {
        $res = $this->postJson('/api/v1/uploads', $this->upload(), $this->key());
        $res->assertStatus(401)->assertHeader('Content-Type', 'application/problem+json')->assertJsonStructure(['type', 'title', 'status']);
        $this->getJson('/api/v1/me')->assertStatus(401);
        $this->postJson('/api/v1/revisions/1/votes', ['stars' => 5])->assertStatus(401);
        $this->putJson('/api/v1/tracks/1/selection', ['revision_id' => 1])->assertStatus(401);
        $this->postJson('/api/v1/playlists', [])->assertStatus(401);
        $this->postJson('/api/v1/reports', [])->assertStatus(401);
    }

    public function test_unverified_and_banned_users_cannot_contribute(): void
    {
        Sanctum::actingAs(User::factory()->unverified()->create());
        $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->assertStatus(403);
        Sanctum::actingAs(User::factory()->create(['banned_at' => now()]));
        $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->assertStatus(403);
    }

    public function test_upload_validates_and_refuses_private(): void
    {
        Sanctum::actingAs(User::factory()->create());
        $this->postJson('/api/v1/uploads', $this->upload(['private' => true]), $this->key())->assertStatus(422)->assertJsonPath('title', 'Private content must not be uploaded');
        $this->postJson('/api/v1/uploads', $this->upload(['content' => 'not a subtitle']), $this->key())->assertStatus(422)->assertJsonPath('title', 'Invalid content');
        $this->postJson('/api/v1/uploads', $this->upload(['kind' => 'bogus']), $this->key())->assertStatus(422)->assertJsonStructure(['errors' => ['kind']]);
        $this->postJson('/api/v1/uploads', $this->upload(), [])->assertStatus(400);
        $this->assertSame(0, Video::query()->count());
    }

    public function test_upload_is_idempotent_by_key_and_by_content(): void
    {
        Sanctum::actingAs(User::factory()->create());
        $h = $this->key();
        $a = $this->postJson('/api/v1/uploads', $this->upload(), $h)->assertCreated();
        $b = $this->postJson('/api/v1/uploads', $this->upload(), $h)->assertCreated()->assertHeader('Idempotent-Replayed', 'true');
        $this->assertSame($a->json('revision.id'), $b->json('revision.id'));
        $this->postJson('/api/v1/uploads', $this->upload(['content' => "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nx\n"]), $h)->assertStatus(422)->assertJsonPath('title', 'Idempotency-Key reuse');
        $again = $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->assertOk()->assertJsonPath('created', false);   // new key, same content
        $this->assertSame($a->json('revision.id'), $again->json('revision.id'));
        $this->assertSame(1, Video::query()->count());
        $this->assertSame(1, Revision::query()->count());
    }

    public function test_lookup_content_etag_and_download_counter(): void
    {
        Sanctum::actingAs(User::factory()->create());
        $up = $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->assertCreated();
        $videoId = $up->json('video.id');
        $trackId = $up->json('track_id');
        $this->app['auth']->forgetGuards();

        $this->postJson('/api/v1/lookup', ['urls' => ['https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=9']])->assertOk()
            ->assertJsonPath('matches.0.video.id', $videoId)->assertJsonPath('matches.0.via', 'url');
        $this->postJson('/api/v1/lookup', ['oshash' => 'zzz'])->assertStatus(422);
        $this->postJson('/api/v1/lookup', ['imdb' => 'tt1234567'])->assertOk()->assertJsonPath('matches', []);

        $res = $this->get("/api/v1/tracks/$trackId/content")->assertOk()->assertHeader('X-Revision-Id', (string) $up->json('revision.id'));
        $this->assertStringContainsString('WEBVTT', $res->getContent());
        $this->assertStringContainsString('text/vtt', $res->headers->get('Content-Type'));
        $etag = $res->headers->get('ETag');
        $this->get("/api/v1/tracks/$trackId/content", ['If-None-Match' => $etag])->assertStatus(304);

        $this->postJson("/api/v1/videos/$videoId/downloads")->assertStatus(202);
        $this->postJson("/api/v1/videos/$videoId/downloads")->assertStatus(202);
        $this->assertSame(2, (int) DB::table('daily_counters')->where('video_id', $videoId)->value('count'));
    }

    public function test_fork_vote_select_flow(): void
    {
        $author = User::factory()->create();
        Sanctum::actingAs($author);
        $up = $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->assertCreated();
        $trackId = $up->json('track_id');
        $rootId = $up->json('revision.id');

        $editor = User::factory()->create();
        Sanctum::actingAs($editor);
        $edited = str_replace('خداحافظ', 'بدرود', self::VTT);
        $fork = $this->postJson("/api/v1/tracks/$trackId/revisions", ['content' => $edited, 'parent_id' => $rootId], $this->key())->assertCreated()
            ->assertJsonPath('fork', true)->assertJsonPath('parent_id', $rootId);
        $forkId = $fork->json('id');

        $this->postJson("/api/v1/revisions/$forkId/votes", ['stars' => 5])->assertStatus(403);   // own revision
        $this->postJson("/api/v1/revisions/$rootId/votes", ['stars' => 9])->assertStatus(422);
        $this->postJson("/api/v1/revisions/$rootId/votes", ['stars' => 4])->assertOk()->assertJsonPath('stars_count', 1);
        $this->postJson("/api/v1/revisions/$rootId/votes", ['stars' => 2])->assertOk()->assertJsonPath('stars_count', 1)->assertJsonPath('stars_average', 2);

        $this->putJson("/api/v1/tracks/$trackId/selection", ['revision_id' => $forkId])->assertOk();
        $this->get("/api/v1/tracks/$trackId/content")->assertOk()->assertHeader('X-Revision-Id', (string) $forkId);
        $this->putJson("/api/v1/tracks/$trackId/selection", ['revision_id' => 99999])->assertStatus(422);
        $tree = $this->getJson("/api/v1/tracks/$trackId")->assertOk()->json('revisions');
        $this->assertCount(2, $tree);
    }

    public function test_device_login_flow_gives_one_token_once(): void
    {
        $code = $this->postJson('/api/v1/device/code', ['name' => 'Laptop', 'platform' => 'linux'])->assertCreated()->json();
        $this->assertMatchesRegularExpression('/^[A-Z0-9]{4}-[A-Z0-9]{4}$/', $code['user_code']);
        $this->assertNotContains($code['device_code'], DB::table('device_codes')->pluck('device_code_hash')->all());   // only the hash is stored

        $this->postJson('/api/v1/device/token', ['device_code' => $code['device_code']])->assertStatus(202)->assertJsonPath('error', 'authorization_pending');
        $this->postJson('/api/v1/device/token', ['device_code' => $code['device_code']])->assertStatus(429)->assertJsonPath('error', 'slow_down');
        $this->postJson('/api/v1/device/token', ['device_code' => str_repeat('x', 48)])->assertStatus(400)->assertJsonPath('error', 'expired_token');

        $user = User::factory()->create();
        $this->actingAs($user)->post('/device', ['user_code' => strtolower($code['user_code']), 'action' => 'approve'])->assertRedirect();
        $this->app['auth']->forgetGuards();
        DB::table('device_codes')->update(['last_polled_at' => now()->subMinute()]);
        $tok = $this->postJson('/api/v1/device/token', ['device_code' => $code['device_code']])->assertOk()->json();
        $this->postJson('/api/v1/device/token', ['device_code' => $code['device_code']])->assertStatus(400);   // single use

        $this->app['auth']->forgetGuards();
        $this->withHeader('Authorization', 'Bearer '.$tok['access_token'])->getJson('/api/v1/me')->assertOk()->assertJsonPath('id', $user->id);
        $devices = $this->withHeader('Authorization', 'Bearer '.$tok['access_token'])->getJson('/api/v1/me/devices')->assertOk()->json('devices');
        $this->assertCount(1, $devices);
        $this->assertTrue($devices[0]['current']);

        $this->withHeader('Authorization', 'Bearer '.$tok['access_token'])->deleteJson('/api/v1/me/devices/'.$devices[0]['id'])->assertNoContent();
        $this->app['auth']->forgetGuards();
        $this->withHeader('Authorization', 'Bearer '.$tok['access_token'])->getJson('/api/v1/me')->assertStatus(401);
    }

    public function test_denied_device_code_is_rejected(): void
    {
        $code = $this->postJson('/api/v1/device/code', ['name' => 'Phone', 'platform' => 'android'])->json();
        $this->actingAs(User::factory()->create())->post('/device', ['user_code' => $code['user_code'], 'action' => 'deny'])->assertRedirect();
        $this->app['auth']->forgetGuards();
        $this->postJson('/api/v1/device/token', ['device_code' => $code['device_code']])->assertStatus(400)->assertJsonPath('error', 'access_denied');
    }

    public function test_cannot_revoke_another_users_device(): void
    {
        $a = User::factory()->create();
        $device = Device::query()->create(['user_id' => $a->id, 'name' => 'x', 'platform' => 'linux']);
        Sanctum::actingAs(User::factory()->create());
        $this->deleteJson('/api/v1/me/devices/'.$device->id)->assertStatus(404);
    }

    public function test_latest_trending_search_and_playlists(): void
    {
        Sanctum::actingAs($u = User::factory()->create());
        foreach (['Alpha', 'Beta', 'Gamma'] as $i => $t) {
            $this->postJson('/api/v1/uploads', $this->upload(['video' => ['title' => $t, 'urls' => ["https://youtu.be/AAAAAAAAAA$i"], 'oshash' => str_repeat((string) $i, 16)]]), $this->key())->assertCreated();
        }
        $this->app['auth']->forgetGuards();
        $p1 = $this->getJson('/api/v1/latest?limit=2')->assertOk();
        $this->assertSame(['Gamma', 'Beta'], array_column($p1->json('items'), 'title'));
        $p2 = $this->getJson('/api/v1/latest?limit=2&cursor='.$p1->json('next_cursor'))->assertOk();
        $this->assertSame(['Alpha'], array_column($p2->json('items'), 'title'));
        $this->assertNull($p2->json('next_cursor'));
        $this->getJson('/api/v1/latest?cursor=garbage')->assertOk();
        $this->getJson('/api/v1/latest?limit=500')->assertStatus(422);

        $alpha = Video::query()->where('title', 'Alpha')->value('id');
        $this->postJson("/api/v1/videos/$alpha/downloads")->assertStatus(202);
        $this->getJson('/api/v1/trending')->assertOk()->assertJsonPath('items.0.title', 'Alpha');
        $this->getJson('/api/v1/search?q=سلام')->assertOk()->assertJsonStructure(['results', 'next_cursor', 'did_you_mean', 'query']);
        $this->getJson('/api/v1/search')->assertStatus(422);
        $this->getJson('/api/v1/search/suggest?q=al')->assertOk()->assertJsonPath('suggestions.0', 'alpha');
        $this->getJson('/api/v1/leaderboard?period=week')->assertOk();

        Sanctum::actingAs($u);
        $pl = $this->postJson('/api/v1/playlists', ['title' => 'My <b>list</b>', 'items' => [['title' => 'One', 'url' => 'https://youtu.be/AAAAAAAAAA0'], ['title' => 'Two']]], $this->key())->assertCreated()->json();
        $this->app['auth']->forgetGuards();
        $show = $this->getJson('/api/v1/playlists/'.$pl['id'])->assertOk();
        $this->assertSame('My list', $show->json('title'));
        $this->assertNotNull($show->json('items.0.video_id'));
        $this->assertNull($show->json('items.1.url'));
        $this->getJson('/api/v1/playlists')->assertOk()->assertJsonPath('items.0.id', $pl['id']);

        Sanctum::actingAs(User::factory()->create());
        $this->postJson("/api/v1/playlists/{$pl['id']}/imports")->assertOk()->assertJsonCount(2, 'items');
        $this->deleteJson('/api/v1/playlists/'.$pl['id'])->assertStatus(403);
        $this->postJson('/api/v1/reports', ['revision_id' => 1, 'reason' => 'spam'])->assertStatus(202);
        $this->postJson('/api/v1/reports', ['revision_id' => 1, 'reason' => 'spam'])->assertStatus(202);   // double submit
        $this->assertSame(1, DB::table('reports')->count());
        $this->postJson('/api/v1/reports', ['reason' => 'spam'])->assertStatus(422);
    }

    public function test_hidden_videos_and_revisions_are_not_served(): void
    {
        Sanctum::actingAs(User::factory()->create());
        $up = $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->json();
        DB::table('videos')->update(['hidden_at' => now()]);
        $this->app['auth']->forgetGuards();
        $this->getJson('/api/v1/videos/'.$up['video']['id'])->assertStatus(403);
        $this->get('/api/v1/tracks/'.$up['track_id'].'/content')->assertStatus(404);
        $this->postJson('/api/v1/videos/'.$up['video']['id'].'/downloads')->assertStatus(404);
        $this->getJson('/api/v1/latest')->assertJsonPath('items', []);
    }

    public function test_api_responses_are_never_publicly_cached_when_authenticated(): void
    {
        Sanctum::actingAs(User::factory()->create());
        $r = $this->getJson('/api/v1/me');
        $this->assertStringContainsString('no-store', $r->headers->get('Cache-Control'));
        $this->app['auth']->forgetGuards();
        $public = $this->getJson('/api/v1/latest');
        $this->assertStringContainsString('public', $public->headers->get('Cache-Control'));
        $this->assertNotNull($public->headers->get('ETag'));
    }

    public function test_rate_limit_is_per_real_client_address(): void
    {
        for ($i = 0; $i < 10; $i++) {
            $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.9'])->postJson('/api/v1/device/code', ['name' => 'a', 'platform' => 'linux'])->assertCreated();
        }
        $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.9'])->postJson('/api/v1/device/code', ['name' => 'a', 'platform' => 'linux'])->assertStatus(429)
            ->assertHeader('Content-Type', 'application/problem+json');
        // another visitor is unaffected
        $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.10'])->postJson('/api/v1/device/code', ['name' => 'a', 'platform' => 'linux'])->assertCreated();
    }

    public function test_forwarded_headers_from_a_non_cloudflare_peer_are_ignored(): void
    {
        $this->app['router']->get('/__ip', fn (Request $r) => $r->ip());
        $spoof = ['CF-Connecting-IP' => '1.2.3.4', 'X-Forwarded-For' => '5.6.7.8'];
        $this->withServerVariables(['REMOTE_ADDR' => '198.51.100.7'])->get('/__ip', $spoof)->assertSee('198.51.100.7');
        // a genuine Cloudflare edge (173.245.48.0/20) is believed
        $this->withServerVariables(['REMOTE_ADDR' => '173.245.48.5'])->get('/__ip', $spoof)->assertSee('1.2.3.4');
        // an invalid header value from Cloudflare falls back to the peer
        $this->withServerVariables(['REMOTE_ADDR' => '173.245.48.5'])->get('/__ip', ['CF-Connecting-IP' => 'junk'])->assertSee('173.245.48.5');
        // IPv6 edge
        $this->withServerVariables(['REMOTE_ADDR' => '2606:4700::1'])->get('/__ip', $spoof)->assertSee('1.2.3.4');
    }

    public function test_trusted_proxy_forwarded_for_is_walked_from_the_right(): void
    {
        config(['hub.trusted_proxies' => ['172.18.0.0/16']]);
        $this->app['router']->get('/__ip', fn (Request $r) => $r->ip());
        $hdr = ['X-Forwarded-For' => '9.9.9.9, 198.51.100.20, 172.18.0.2'];
        $this->withServerVariables(['REMOTE_ADDR' => '172.18.0.3'])->get('/__ip', $hdr)->assertSee('198.51.100.20');
        $this->withServerVariables(['REMOTE_ADDR' => '172.19.0.3'])->get('/__ip', $hdr)->assertSee('172.19.0.3');   // not a trusted proxy
    }

    // ---- OpenAPI ----

    /** @return array<string, mixed> */
    private function spec(): array
    {
        return Yaml::parseFile(base_path('openapi.yaml'));
    }

    public function test_openapi_matches_the_registered_routes(): void
    {
        $spec = $this->spec();
        $this->assertSame('3.1.0', $spec['openapi']);
        $documented = [];
        foreach ($spec['paths'] as $path => $ops) {
            foreach (array_keys($ops) as $method) {
                $documented[] = strtoupper($method).' /api/v1'.preg_replace('/\{\w+\}/', '{}', $path);
            }
        }
        $actual = [];
        foreach ($this->app['router']->getRoutes() as $route) {
            if (str_starts_with($route->uri(), 'api/v1/')) {
                foreach ($route->methods() as $m) {
                    if (! in_array($m, ['HEAD'], true)) {
                        $actual[] = $m.' /'.preg_replace('/\{\w+\}/', '{}', $route->uri());
                    }
                }
            }
        }
        sort($documented);
        sort($actual);
        $this->assertSame($actual, $documented, 'openapi.yaml and routes/api.php must list the same operations');
    }

    /** @param  array<string, mixed>  $schema */
    private function conforms(mixed $data, array $schema, array $spec, string $at = '$'): void
    {
        if (isset($schema['$ref'])) {
            $node = $spec;
            foreach (explode('/', ltrim($schema['$ref'], '#/')) as $part) {
                $node = $node[$part];
            }
            $this->conforms($data, $node, $spec, $at);

            return;
        }
        foreach ($schema['allOf'] ?? [] as $sub) {
            $this->conforms($data, $sub, $spec, $at);
        }
        if (isset($schema['type'])) {
            $types = (array) $schema['type'];
            $actual = match (true) {
                $data === null => 'null', is_bool($data) => 'boolean', is_int($data) => 'integer', is_float($data) => 'number',
                is_string($data) => 'string', is_array($data) && array_is_list($data) => 'array', default => 'object',
            };
            $ok = in_array($actual, $types, true) || ($actual === 'integer' && in_array('number', $types, true)) || ($actual === 'array' && $data === [] && in_array('object', $types, true));
            $this->assertTrue($ok, "$at is $actual, spec says ".implode('|', $types));
        }
        if (is_array($data) && ! array_is_list($data)) {
            foreach ($schema['required'] ?? [] as $key) {
                $this->assertArrayHasKey($key, $data, "$at.$key is required by the spec");
            }
            foreach ($schema['properties'] ?? [] as $key => $sub) {
                if (array_key_exists($key, $data)) {
                    $this->conforms($data[$key], $sub, $spec, "$at.$key");
                }
            }
        } elseif (is_array($data) && isset($schema['items'])) {
            foreach ($data as $i => $item) {
                $this->conforms($item, $schema['items'], $spec, "{$at}[$i]");
            }
        }
    }

    public function test_main_responses_conform_to_the_openapi_schemas(): void
    {
        $spec = $this->spec();
        $schema = fn (string $path, string $method, string $status = '200', string $type = 'application/json') => $spec['paths'][$path][$method]['responses'][$status]['content'][$type]['schema'];

        Sanctum::actingAs($u = User::factory()->create());
        $up = $this->postJson('/api/v1/uploads', $this->upload(), $this->key())->assertCreated();
        $this->conforms($up->json(), $schema('/uploads', 'post', '201'), $spec);
        $trackId = $up->json('track_id');
        $videoId = $up->json('video.id');
        $this->conforms($this->getJson('/api/v1/me')->json(), $schema('/me', 'get'), $spec);
        $this->conforms($this->getJson('/api/v1/me/devices')->json(), $schema('/me/devices', 'get'), $spec);
        $this->app['auth']->forgetGuards();

        $this->conforms($this->postJson('/api/v1/lookup', ['oshash' => '0123456789abcdef'])->json(), $schema('/lookup', 'post'), $spec);
        $this->conforms($this->getJson("/api/v1/videos/$videoId")->json(), $schema('/videos/{video}', 'get'), $spec);
        $this->conforms($this->getJson("/api/v1/tracks/$trackId")->json(), $schema('/tracks/{track}', 'get'), $spec);
        $this->conforms($this->getJson('/api/v1/latest')->json(), $schema('/latest', 'get'), $spec);
        $this->conforms($this->getJson('/api/v1/trending')->json(), $schema('/trending', 'get'), $spec);
        $this->conforms($this->getJson('/api/v1/search?q=سلام')->json(), $schema('/search', 'get'), $spec);
        $this->conforms($this->postJson('/api/v1/device/code', ['name' => 'x', 'platform' => 'linux'])->json(), $schema('/device/code', 'post', '201'), $spec);
        $this->conforms($this->getJson('/api/v1/leaderboard')->json(), $schema('/leaderboard', 'get'), $spec);
        $problem = $this->postJson('/api/v1/lookup', ['oshash' => 'bad']);
        $this->conforms($problem->json(), $spec['components']['schemas']['Problem'], $spec);
    }
}
