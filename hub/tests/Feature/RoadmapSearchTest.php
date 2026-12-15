<?php

namespace Tests\Feature;

use App\Domain\Roadmaps\CategoryBuilder;
use App\Domain\Roadmaps\RoadmapSearch;
use App\Domain\Roadmaps\Synonyms;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

class RoadmapSearchTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    private function search(string $q, array $o = []): array
    {
        return app(RoadmapSearch::class)->search($q, $o);
    }

    private function slugs(array $ids): array
    {
        return array_map(fn ($id) => (string) DB::table('roadmaps')->where('id', $id)->value('slug'), $ids);
    }

    public function test_title_beats_description_and_typos_still_find_the_roadmap(): void
    {
        $py = $this->roadmap('Python for beginners', 'پایتون از صفر', ['tags' => ['programming']]);
        $other = $this->roadmap('Cooking basics', 'آشپزی', ['description_en' => 'A little python-like snake pasta shape is mentioned once']);
        $res = $this->search('python');
        $this->assertSame($py, $res['ids'][0]);
        $this->assertContains($other, $res['ids']);                       // description mention is found but ranked lower
        $this->assertSame([$py], array_slice($this->search('pyton')['ids'], 0, 1));   // typo
        $this->assertSame($py, $this->search('pyth')['ids'][0]);          // partial word
    }

    public function test_persian_variants_and_synonyms_across_languages(): void
    {
        $py = $this->roadmap('Python course', 'آموزش پایتون');
        $js = $this->roadmap('JavaScript basics', 'جاوااسکریپت مقدماتی');
        $this->assertSame($py, $this->search('پايتون')['ids'][0]);              // Arabic yeh
        $this->assertSame($js, $this->search('javascript')['ids'][0]);
        $this->assertSame($js, $this->search('js')['ids'][0]);                  // built-in synonym js = javascript
        $this->assertSame($js, $this->search('جاوا اسکریپت')['ids'][0]);        // spaced spelling
        $this->assertSame($py, $this->search('python پایتون')['ids'][0]);
    }

    public function test_admin_synonyms_apply_and_flush_the_cache(): void
    {
        $id = $this->roadmap('Grammar essentials', 'قواعد');
        $this->assertSame([$id], $this->search('دستور زبان')['ids']);   // built-in group grammar = گرامر = دستور زبان
        $this->assertSame([$id], $this->search('گرامر')['ids']);
        DB::table('roadmap_synonyms')->insert(['terms' => 'tutorial, آموزش مقدماتی, walkthrough', 'enabled' => true, 'created_at' => now(), 'updated_at' => now()]);
        $this->assertSame([], $this->search('walkthrough')['ids']);               // still cached
        Synonyms::flush();
        $this->roadmap('Quick tutorial for Git', 'گیت');
        $this->assertNotEmpty($this->search('walkthrough')['ids']);
    }

    public function test_unpublished_hidden_and_hidden_category_content_never_appears(): void
    {
        $draft = $this->roadmap('Secret python draft', '', publish: false);
        $hidden = $this->roadmap('Hidden python', '');
        DB::table('roadmaps')->where('id', $hidden)->update(['hidden_at' => now()]);
        $cat = app(CategoryBuilder::class)->create($this->admin(), ['name_fa' => 'پنهان', 'name_en' => 'Offline', 'published' => false]);
        $inCat = $this->roadmap('Python in a closed category', '', ['category_id' => $cat]);
        $shown = $this->roadmap('Visible python', '');
        $ids = $this->search('python')['ids'];
        $this->assertSame([$shown], $ids);
        $this->assertNotContains($draft, $ids);
        $this->assertNotContains($inCat, $ids);
        DB::table('roadmap_categories')->where('id', $cat)->update(['published' => true]);
        $this->assertContains($inCat, $this->search('python')['ids']);
    }

    public function test_featured_and_official_give_a_small_boost_but_relevance_dominates(): void
    {
        $a = $this->roadmap('Guitar lessons', '', ['summary_en' => 'learn guitar']);
        $b = $this->roadmap('Guitar lessons advanced', '');
        DB::table('roadmaps')->where('id', $b)->update(['featured' => true]);
        $this->assertSame($b, $this->search('guitar lessons')['ids'][0]);
        $c = $this->roadmap('Piano', '', ['description_en' => 'guitar lessons guitar lessons']);
        DB::table('roadmaps')->where('id', $c)->update(['featured' => true]);
        $this->assertNotSame($c, $this->search('guitar lessons')['ids'][0]);
    }

    public function test_did_you_mean_and_origin_filter(): void
    {
        $this->roadmap('Photography masterclass', 'عکاسی');
        $res = $this->search('photografy');
        $this->assertSame('photography', $res['suggestion']);
        $member = $this->member();
        $this->roadmap('Photography for kids', '', by: $member, official: false);
        $this->assertCount(1, $this->search('photography', ['origin' => 'community'])['ids']);
        $this->assertCount(2, $this->search('photography')['ids']);
    }

    public function test_similar_roadmaps_share_tags_or_category(): void
    {
        $cat = app(CategoryBuilder::class)->create($this->admin(), ['name_fa' => 'برنامه نویسی', 'name_en' => 'Programming', 'published' => true]);
        $a = $this->roadmap('Python basics', '', ['tags' => ['python', 'coding'], 'category_id' => $cat]);
        $b = $this->roadmap('Python data', '', ['tags' => ['python', 'data'], 'category_id' => $cat]);
        $c = $this->roadmap('Watercolour', '', ['tags' => ['art']]);
        $sim = app(RoadmapSearch::class)->similar($a, 5);
        $this->assertSame([$b], array_slice($sim, 0, 1));
        $this->assertNotContains($a, $sim);
        $this->assertNotContains($c, array_slice($sim, 0, 1));
    }

    public function test_suggest_returns_roadmaps_and_categories(): void
    {
        app(CategoryBuilder::class)->create($this->admin(), ['name_fa' => 'طراحی', 'name_en' => 'Design', 'published' => true]);
        $this->roadmap('Design systems', 'سیستم طراحی');
        $this->get('/learn/suggest?q=desig')->assertOk()->assertJsonPath('roadmaps.0.title', 'سیستم طراحی')->assertJsonPath('categories.0.name', 'طراحی');
        $this->get('/learn/suggest?q=d')->assertOk()->assertJsonPath('roadmaps', []);
    }
}
