<?php

namespace Tests\Feature;

use App\Domain\Content\RevisionService;
use App\Domain\Content\VoteService;
use App\Domain\Moderation\Actions;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use App\Social\Events\RoadmapChanged;
use App\Social\Leaderboard;
use App\Social\Marks;
use App\Social\Points;
use App\Social\RoadmapSource;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class LeaderboardTest extends TestCase
{
    use RefreshDatabase;

    private function vtt(int $n = 6): string
    {
        $s = "WEBVTT\n";
        foreach (range(0, $n - 1) as $i) {
            $s .= sprintf("\n00:00:%02d.000 --> 00:00:%02d.800\nLine %d\n", $i * 3, $i * 3 + 2, $i);
        }

        return $s;
    }

    /** @return array{0: Revision, 1: User, 2: Video} */
    private function publish(?User $author = null, string $lang = 'fa'): array
    {
        $author ??= User::factory()->create();
        $video = Video::query()->create(['title' => 'V'.uniqid(), 'has_subtitle' => true]);
        $track = Track::query()->create(['video_id' => $video->id, 'language' => $lang, 'kind' => Track::SUBTITLE]);

        return [app(RevisionService::class)->store($track, $author->id, $this->vtt())['revision'], $author, $video];
    }

    private function board(string $period = 'day'): array
    {
        app(Leaderboard::class)->aggregateAll();

        return app(Leaderboard::class)->page($period);
    }

    public function test_empty_board_is_honest(): void
    {
        $page = $this->board();
        $this->assertSame([], $page['items']);
        $this->assertTrue($page['empty']);
        $this->get('/community/leaderboard')->assertOk();
        $this->getJson('/api/v1/leaderboard?period=month')->assertOk()->assertJson(['period' => 'month', 'items' => []]);
    }

    public function test_publishing_scores_and_ranks(): void
    {
        [, $a] = $this->publish();
        [, $b] = $this->publish();
        $this->publish($b);
        $page = $this->board('week');
        $this->assertCount(2, $page['items']);
        $this->assertSame($b->id, $page['items'][0]['user_id']);
        $this->assertSame(1, $page['items'][0]['rank']);
        $this->assertGreaterThan($page['items'][1]['points'], $page['items'][0]['points']);
        $this->assertSame($page['items'][0]['points'], $page['items'][0]['breakdown']['subtitles']);
        $this->assertSame($a->id, $page['items'][1]['user_id']);
    }

    public function test_per_video_daily_cap(): void
    {
        $author = User::factory()->create();
        [, , $video] = $this->publish($author);
        $track = Track::query()->where('video_id', $video->id)->first();
        foreach (range(1, 8) as $i) {
            app(RevisionService::class)->store($track, $author->id, str_replace('Line', "Line v$i", $this->vtt(6 + $i)));
        }
        $this->assertSame((int) config('social.caps.subtitle_per_video_day'), $this->board()['items'][0]['points']);
    }

    public function test_self_reactions_earn_nothing_and_foreign_ones_do(): void
    {
        [$rev, $author] = $this->publish();
        $base = $this->board()['items'][0]['points'];
        app(Marks::class)->set($author, 'like', 'revision', $rev->id, true);
        $this->assertSame($base, $this->board()['items'][0]['points']);
        $fan = User::factory()->create();
        app(Marks::class)->set($fan, 'like', 'revision', $rev->id, true);
        app(VoteService::class)->vote($rev->id, $fan, 5);
        $row = $this->board()['items'][0];
        $this->assertSame($base + 2, $row['points']);
        $this->assertSame(2, $row['breakdown']['stars']);
        app(Marks::class)->set($fan, 'like', 'revision', $rev->id, false);   // withdrawing takes the point back
        $this->assertSame($base + 1, $this->board()['items'][0]['points']);
    }

    public function test_hidden_banned_and_hidden_profile_users_are_excluded_and_restored(): void
    {
        [$rev, $author] = $this->publish();
        [, $banned] = $this->publish();
        [, $hiddenProfile] = $this->publish();
        $banned->forceFill(['banned_at' => now()])->save();
        DB::table('hidden_profiles')->insert(['user_id' => $hiddenProfile->id, 'hidden_at' => now()]);
        $this->assertSame([$author->id], array_column($this->board()['items'], 'user_id'));
        $mod = User::factory()->create(['role' => 'moderator']);
        app(Actions::class)->setHidden($mod, 'revision', $rev->id, true);
        $this->assertSame([], $this->board()['items']);
        app(Actions::class)->setHidden($mod, 'revision', $rev->id, false);
        $this->assertSame([$author->id], array_column($this->board()['items'], 'user_id'));
    }

    public function test_aggregation_is_idempotent(): void
    {
        $this->publish();
        $first = $this->board('all');
        $this->artisan('social:aggregate --rebuild --days=3')->assertSuccessful();
        $this->artisan('social:aggregate --rebuild --days=3')->assertSuccessful();
        $this->assertSame($first['items'], app(Leaderboard::class)->page('all')['items']);
        $this->assertSame(1, DB::table('social_leaderboard')->where('period', 'all')->count());
    }

    public function test_own_rank_and_api_shapes(): void
    {
        [, $a] = $this->publish();
        app(Leaderboard::class)->aggregateAll();
        $this->getJson('/api/v1/leaderboard?period=week')->assertOk()->assertJsonPath('items.0.user_id', $a->id)->assertJsonPath('items.0.rank', 1)->assertJsonStructure(['items' => [['rank', 'name', 'points', 'avatar', 'breakdown' => ['subtitles', 'roadmaps', 'stars'], 'trend']]]);
        $this->getJson('/api/v1/leaderboard?period=year')->assertStatus(422);
        $this->getJson('/api/v1/me/leaderboard')->assertUnauthorized();
        $this->actingAs($a, 'sanctum')->getJson('/api/v1/me/leaderboard?period=all')->assertOk()->assertJsonPath('me.rank', 1);
        $this->actingAs($a)->get('/community/leaderboard')->assertOk();
        $this->get("/community/u/{$a->id}")->assertOk();
    }

    public function test_roadmaps_count_through_the_source_and_vanish_when_hidden(): void
    {
        $owner = User::factory()->create();
        $learner = User::factory()->create();
        $visible = true;
        $this->app->instance(RoadmapSource::class, new class($owner->id, $learner->id, $visible) implements RoadmapSource
        {
            public function __construct(private int $owner, private int $learner, public bool &$visible) {}

            public function published(int $roadmapId): ?array
            {
                return $this->visible ? ['owner' => $this->owner, 'lessons' => 4, 'day' => now('Asia/Tehran')->toDateString()] : null;
            }

            public function learners(int $roadmapId): array
            {
                return [['user' => $this->learner, 'kind' => 'complete', 'day' => now('Asia/Tehran')->toDateString()], ['user' => $this->owner, 'kind' => 'start', 'day' => now('Asia/Tehran')->toDateString()]];
            }

            public function visibleIds(): array
            {
                return $this->visible ? [7] : [];
            }
        });
        Points::roadmap(new RoadmapChanged(7));
        Points::roadmap(new RoadmapChanged(7));   // repeated events are harmless
        $row = $this->board()['items'][0];
        $this->assertSame($owner->id, $row['user_id']);
        $this->assertSame(5 + 4 + 3, $row['breakdown']['roadmaps']);   // publish base + lessons + one completion; the owner's own start earns nothing
        $visible = false;
        Points::roadmap(7);
        $this->assertSame([], $this->board()['items']);
    }
}
