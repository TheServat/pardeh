<?php

namespace Tests\Feature;

use App\Domain\Identity\VideoMatcher;
use App\Models\Video;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

class IdentityTest extends TestCase
{
    use RefreshDatabase;

    /** @return list<int> */
    private function hashes(int $n, int $seed): array
    {
        mt_srand($seed);

        return array_map(fn () => mt_rand(0, 0xFFFFFFFF), range(1, $n));
    }

    public function test_lookup_by_any_youtube_form_and_oshash(): void
    {
        $m = app(VideoMatcher::class);
        $r = $m->resolve(['urls' => ['https://youtu.be/dQw4w9WgXcQ'], 'oshash' => '0123456789abcdef'], ['title' => 'T']);
        $this->assertTrue($r['created']);
        $this->assertSame(Video::PLATFORM_YOUTUBE, $r['video']->platform);
        $hit = $m->lookup(['urls' => ['https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=5']]);
        $this->assertSame($r['video']->id, $hit[0]['video_id']);
        $this->assertGreaterThanOrEqual(0.9, $hit[0]['confidence']);
        $this->assertSame(1.0, $m->lookup(['oshash' => '0123456789ABCDEF'])[0]['confidence']);
        $this->assertSame([], $m->lookup(['urls' => ['https://vimeo.com/999']]));
    }

    public function test_confirmed_match_links_new_identifiers_idempotently(): void
    {
        $m = app(VideoMatcher::class);
        $first = $m->resolve(['urls' => ['https://youtu.be/dQw4w9WgXcQ']], ['title' => 'T'])['video'];
        $again = $m->resolve(['urls' => ['https://youtu.be/dQw4w9WgXcQ', 'https://www.aparat.com/v/abc'], 'oshash' => 'aaaaaaaaaaaaaaaa', 'imdb' => 'tt1234567'], ['title' => 'T']);
        $this->assertFalse($again['created']);
        $this->assertSame($first->id, $again['video']->id);
        $m->resolve(['urls' => ['https://www.aparat.com/v/abc'], 'oshash' => 'aaaaaaaaaaaaaaaa'], ['title' => 'T']);   // retry
        $this->assertSame(4, DB::table('video_identifiers')->where('video_id', $first->id)->count());
        $this->assertSame(1, Video::query()->count());
    }

    public function test_imdb_alone_is_not_a_confirmed_match(): void
    {
        $m = app(VideoMatcher::class);
        $m->resolve(['imdb' => 'tt7654321'], ['title' => 'A']);
        $r = $m->resolve(['imdb' => 'tt7654321', 'oshash' => 'bbbbbbbbbbbbbbbb'], ['title' => 'B']);
        $this->assertTrue($r['created']);          // a different file of the same title is a new video
        $this->assertSame(0.5, $r['matches'][0]['confidence']);
    }

    public function test_fuzzy_fingerprint_match_returns_confidence_and_time_shift(): void
    {
        $m = app(VideoMatcher::class);
        $stored = $this->hashes(900, 11);
        $video = $m->resolve(['fingerprint' => ['duration' => 600, 'hashes' => $stored]], ['title' => 'Film'])['video'];
        // Another release: 30 hashes of extra intro, 8% bit noise, duration within 2 s.
        mt_srand(12);
        $client = array_map(function (int $x) {
            for ($b = 0; $b < 32; $b++) {
                if (mt_rand(0, 99) < 8) {
                    $x ^= 1 << $b;
                }
            }

            return $x;
        }, array_slice($stored, 30, 450));
        $hit = $m->lookup(['fingerprint' => ['duration' => 601, 'hashes' => $client]]);
        $this->assertSame($video->id, $hit[0]['video_id']);
        $this->assertSame('chromaprint', $hit[0]['via']);
        $this->assertGreaterThan(0.8, $hit[0]['confidence']);
        $this->assertEqualsWithDelta(-3.71, $hit[0]['shift_s'], 0.01);
        // too different a duration or unrelated audio: no match
        $this->assertSame([], $m->lookup(['fingerprint' => ['duration' => 700, 'hashes' => $client]]));
        $this->assertSame([], $m->lookup(['fingerprint' => ['duration' => 600, 'hashes' => $this->hashes(450, 77)]]));
    }

    public function test_fingerprint_storage_is_bounded_and_deduplicated(): void
    {
        $m = app(VideoMatcher::class);
        $h = $this->hashes(900, 21);
        $video = $m->resolve(['fingerprint' => ['duration' => 300, 'hashes' => $h]], ['title' => 'X'])['video'];
        $m->link($video, ['fingerprint' => ['duration' => 300, 'hashes' => $h]]);
        $this->assertSame(1, DB::table('fingerprints')->count());
        $this->assertSame(128, DB::table('fingerprint_index')->count());
    }
}
