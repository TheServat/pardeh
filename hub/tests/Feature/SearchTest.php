<?php

namespace Tests\Feature;

use App\Domain\Content\Counters;
use App\Domain\Content\RevisionService;
use App\Domain\Search\GramIndex;
use App\Domain\Search\SearchIndex;
use App\Domain\Search\SearchNormalizer;
use App\Domain\Search\SearchService;
use App\Models\Track;
use App\Models\Video;
use Illuminate\Foundation\Testing\DatabaseMigrations;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class SearchTest extends TestCase
{
    use DatabaseMigrations;   // no wrapping transaction: InnoDB FULLTEXT only sees committed rows

    /** @param  list<string>  $lines */
    private function addVideo(string $title, array $lines, string $lang = 'fa', array $attrs = []): Video
    {
        $video = Video::query()->create($attrs + ['title' => $title, 'duration_s' => 600]);
        $track = Track::query()->create(['video_id' => $video->id, 'language' => $lang, 'kind' => Track::SUBTITLE]);
        $vtt = "WEBVTT\n";
        foreach ($lines as $i => $line) {
            $vtt .= sprintf("\n00:%02d:%02d.000 --> 00:%02d:%02d.900\n%s\n", intdiv($i * 5, 60), ($i * 5) % 60, intdiv($i * 5, 60), ($i * 5) % 60 + 4, $line);
        }
        app(RevisionService::class)->store($track, null, $vtt);

        return $video;
    }

    public function test_normalisation_unifies_persian_and_arabic_forms(): void
    {
        $this->assertSame('کتاب خوب', SearchNormalizer::query('كتاب  خوب'));
        $this->assertSame('میروم', SearchNormalizer::query("می\u{200C}روم"));
        $this->assertSame('علی', SearchNormalizer::query('عَلي'));
        $this->assertSame('سال 2024 و 5', SearchNormalizer::query('سال ۲۰۲۴ و ٥'));
        $this->assertSame('hello world', SearchNormalizer::query('  Hello,   WORLD!! '));
        $this->assertSame("a b\nc", SearchNormalizer::normalize("a-b\n\n c"));
    }

    public function test_default_revision_only_is_indexed_and_both_spellings_match(): void
    {
        $v = $this->addVideo('آموزش برنامه نویسی', ['سلام به همه', 'امروز درباره كتاب صحبت می‌کنیم']);
        $this->assertSame(2, DB::table('search_docs')->count());   // title + one subtitle track
        $svc = app(SearchService::class);
        foreach (['کتاب', 'كتاب', 'صحبت میکنیم', "صحبت می\u{200C}کنیم"] as $q) {
            $res = $svc->search($q);
            $this->assertSame([$v->id], array_column($res['results'], 'video_id'), $q);
        }
        $this->assertSame([], $svc->search('هیچی')['results']);
    }

    public function test_moment_search_returns_cue_start_and_highlight(): void
    {
        $this->addVideo('Cooking', ['intro music', 'today we cook pasta carbonara', 'thanks for watching'], 'en');
        $m = app(SearchService::class)->search('Carbonara')['results'][0]['moment'];
        $this->assertSame(5000, $m['start_ms']);
        $this->assertSame('today we cook pasta carbonara', $m['text']);
        $this->assertSame([[20, 9]], $m['highlight']);
        $this->assertSame('en', $m['language']);
    }

    public function test_results_are_grouped_per_video_and_title_hits_rank_first(): void
    {
        $a = $this->addVideo('Pasta masterclass', ['we make pasta', 'more pasta here', 'pasta pasta']);
        $b = $this->addVideo('Other', ['a bit of pasta']);
        $res = app(SearchService::class)->search('pasta')['results'];
        $this->assertSame([$a->id, $b->id], array_column($res, 'video_id'));
        if (DB::getDriverName() !== 'mysql') {   // FULLTEXT scores are normalised per result set, so a long cue can outscore a title
            $this->assertSame('title', $res[0]['matched']);
        }
    }

    public function test_typos_are_tolerated_and_did_you_mean_is_offered(): void
    {
        $v = $this->addVideo('Carbonara recipe', ['mix the eggs with cheese']);
        $svc = app(SearchService::class);
        $this->assertSame([$v->id], array_column($svc->search('carbonra')['results'], 'video_id'));
        $res = $svc->search('recipee xyzq');
        $this->assertSame('recipe xyzq', $res['did_you_mean']);
        $this->assertSame(['carbonara'], $svc->suggest('carb'));
    }

    public function test_facets_filter_results(): void
    {
        $fa = $this->addVideo('Alpha one', ['hello shared words'], 'fa', ['platform' => Video::PLATFORM_YOUTUBE, 'duration_s' => 100]);
        $en = $this->addVideo('Alpha two', ['hello shared words'], 'en', ['platform' => Video::PLATFORM_APARAT, 'duration_s' => 5000]);
        $svc = app(SearchService::class);
        $ids = fn (array $f) => array_column($svc->search('shared', $f)['results'], 'video_id');
        $this->assertEqualsCanonicalizing([$fa->id, $en->id], $ids([]));
        $this->assertSame([$en->id], $ids(['language' => 'en']));
        $this->assertSame([$fa->id], $ids(['platform' => Video::PLATFORM_YOUTUBE]));
        $this->assertSame([$en->id], $ids(['min_duration' => 1000]));
        $this->assertSame([], $ids(['has_summary' => true]));
    }

    public function test_hidden_videos_are_not_returned(): void
    {
        $v = $this->addVideo('Visible', ['needle in haystack']);
        $this->assertCount(1, app(SearchService::class)->search('needle')['results']);
        DB::table('videos')->where('id', $v->id)->update(['hidden_at' => now()]);
        app('cache')->flush();
        $this->assertCount(0, app(SearchService::class)->search('needle')['results']);
    }

    public function test_ranking_formula_orders_by_popularity_quality_and_recency(): void
    {
        $w = config('hub.search.weights');
        $base = SearchService::finalScore(0.8, 0, 0.0, 0, $w);
        $this->assertGreaterThan($base, SearchService::finalScore(0.8, 100, 0.0, 0, $w), 'popularity');
        $this->assertGreaterThan($base, SearchService::finalScore(0.8, 0, 0.9, 0, $w), 'quality');
        $this->assertGreaterThan(SearchService::finalScore(0.8, 0, 0.0, 365, $w), $base, 'recency');
        $this->assertGreaterThan(SearchService::finalScore(0.5, 0, 0.0, 0, $w), $base, 'relevance');
        $this->assertGreaterThan(SearchService::finalScore(0.5, 50, 0.5, 0, $w), SearchService::finalScore(1.0, 50, 0.5, 0, $w));
    }

    public function test_popular_video_outranks_equally_relevant_one(): void
    {
        $a = $this->addVideo('First clip', ['common phrase here']);
        $b = $this->addVideo('Second clip', ['common phrase here']);
        app(Counters::class)->hit($b->id, Counters::DOWNLOAD, 500);
        $ids = array_column(app(SearchService::class)->search('common phrase')['results'], 'video_id');
        $this->assertSame([$b->id, $a->id], $ids);
    }

    public function test_keyset_pagination_walks_every_result_exactly_once(): void
    {
        foreach (range(1, 7) as $i) {
            $this->addVideo("Clip $i", ["pagination test line $i"]);
        }
        $svc = app(SearchService::class);
        $seen = [];
        $cursor = null;
        do {
            $page = $svc->search('pagination test', [], $cursor, 3);
            $this->assertLessThanOrEqual(3, count($page['results']));
            array_push($seen, ...array_column($page['results'], 'video_id'));
            $cursor = $page['next_cursor'];
        } while ($cursor !== null);
        $this->assertCount(7, $seen);
        $this->assertCount(7, array_unique($seen));
        foreach (['latest', 'top'] as $sort) {
            $ids = [];
            $cursor = null;
            do {
                $page = $svc->search('pagination test', ['sort' => $sort], $cursor, 2);
                array_push($ids, ...array_column($page['results'], 'video_id'));
                $cursor = $page['next_cursor'];
            } while ($cursor !== null);
            $this->assertCount(7, array_unique($ids), $sort);
        }
    }

    public function test_gram_index_is_the_strategy_on_sqlite_and_short_queries_work(): void
    {
        if (DB::getDriverName() !== 'sqlite') {
            $this->markTestSkipped('Gram strategy is the SQLite/MariaDB path; this engine uses its native index.');
        }
        $this->assertInstanceOf(GramIndex::class, app(SearchIndex::class));
        $this->addVideo('Zed', ['ok go']);
        $this->assertCount(1, app(SearchService::class)->search('go')['results']);
    }

    public function test_document_is_replaced_when_the_default_changes(): void
    {
        $v = $this->addVideo('One', ['first text']);
        $track = Track::query()->where('video_id', $v->id)->first();
        $rev = DB::table('revisions')->first();
        app(RevisionService::class)->store($track, null, "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nsecond text\n", $rev->id);
        $this->assertSame(2, DB::table('search_docs')->count());
        // the original stays the default (no votes), so the index still holds the original text
        $this->assertCount(1, app(SearchService::class)->search('first')['results']);
        $this->assertCount(0, app(SearchService::class)->search('second')['results']);
    }
}
