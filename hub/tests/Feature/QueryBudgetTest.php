<?php

namespace Tests\Feature;

use App\Models\User;
use App\Social\Leaderboard;
use App\Social\Marks;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

/**
 * Query budgets: a page costs the same number of queries whether it lists 3 items or 12 (no N+1), and stays under a ceiling.
 * The count is measured with the query log around one request.
 */
class QueryBudgetTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    private function queries(callable $request): int
    {
        DB::flushQueryLog();
        DB::enableQueryLog();
        $request();
        $n = count(DB::getQueryLog());
        DB::disableQueryLog();

        return $n;
    }

    /** Grows the data between two measurements and asserts the count did not grow with it. */
    private function bounded(callable $grow, callable $request, int $ceiling): void
    {
        $grow(3);
        $request();   // warm caches (settings, feed order) so both measurements see the same state
        $small = $this->queries($request);
        $grow(9);
        $request();
        $large = $this->queries($request);
        $this->assertSame($small, $large, "query count grew with the data ($small -> $large)");
        $this->assertLessThanOrEqual($ceiling, $large);
    }

    public function test_the_community_feed_and_profile_are_bounded(): void
    {
        $viewer = $this->member();
        $author = $this->member(['username' => 'prolific', 'username_key' => \App\Domain\Profile\Username::key('prolific')]);
        $n = 0;
        $grow = function (int $count) use (&$n, $author, $viewer): void {
            foreach (range(1, $count) as $_) {
                $other = $this->member();
                $hub = $this->hubVideo('v'.str_pad((string) (++$n), 10, 'x'), ['en'], $n % 2 === 0 ? $author->id : $other->id);
                app(Marks::class)->set($viewer, 'like', 'revision', $hub['revisions']['en']->id, true);
            }
        };
        $this->bounded($grow, fn () => $this->actingAs($viewer)->get('/community?tab=latest')->assertOk(), 45);
        $this->bounded(fn () => null, fn () => $this->actingAs($viewer)->get('/community/u/prolific')->assertOk(), 45);
        $this->bounded(fn () => null, fn () => $this->actingAs($viewer)->getJson('/api/v1/me/feed?tab=latest')->assertOk(), 40);
    }

    public function test_roadmap_pages_are_bounded(): void
    {
        $n = 0;
        $grow = function (int $count) use (&$n): void {
            foreach (range(1, $count) as $_) {
                $owner = $this->member();
                $id = $this->roadmap('Path '.(++$n), '', by: $owner, official: false);
                $fan = $this->member();
                app(Marks::class)->set($fan, 'like', 'roadmap', $id, true);
            }
        };
        $this->bounded($grow, fn () => $this->get('/learn')->assertOk(), 40);
        $this->bounded(fn () => null, fn () => $this->getJson('/api/v1/roadmaps')->assertOk(), 40);
        $slug = (string) DB::table('roadmaps')->orderBy('id')->value('slug');
        $this->bounded(fn () => null, fn () => $this->get('/learn/'.$slug)->assertOk(), 60);
    }

    public function test_the_leaderboard_api_and_page_are_bounded(): void
    {
        $grow = function (int $count): void {
            foreach (range(1, $count) as $_) {
                $u = $this->member();
                $this->roadmap('Board '.$u->id, '', by: $u, official: false);
            }
            app(Leaderboard::class)->aggregateAll();
        };
        $this->bounded($grow, fn () => $this->getJson('/api/v1/leaderboard?period=all')->assertOk(), 15);
        $this->bounded(fn () => null, fn () => $this->get('/community/leaderboard?period=all')->assertOk(), 40);
    }
}
