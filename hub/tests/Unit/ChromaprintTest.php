<?php

namespace Tests\Unit;

use App\Domain\Identity\Chromaprint;
use Tests\TestCase;

class ChromaprintTest extends TestCase
{
    /** @return list<int> */
    private function random(int $n, int $seed): array
    {
        mt_srand($seed);

        return array_map(fn () => mt_rand(0, 0xFFFFFFFF), range(1, $n));
    }

    /** @param  list<int>  $h
     * @return list<int> */
    private function noisy(array $h, float $rate, int $seed): array
    {
        mt_srand($seed);

        return array_map(function (int $x) use ($rate) {
            for ($b = 0; $b < 32; $b++) {
                if (mt_rand() / mt_getrandmax() < $rate) {
                    $x ^= 1 << $b;
                }
            }

            return $x;
        }, $h);
    }

    public function test_pack_round_trips_and_is_compact(): void
    {
        $h = $this->random(1000, 1);
        $packed = Chromaprint::pack($h);
        $this->assertSame($h, Chromaprint::unpack($packed));
        $this->assertLessThan(4100, strlen($packed));
    }

    public function test_pack_keeps_only_the_head(): void
    {
        $this->assertCount(1454, Chromaprint::unpack(Chromaprint::pack($this->random(5000, 2))));
    }

    public function test_reencode_with_noise_matches_and_unrelated_does_not(): void
    {
        $stored = $this->random(800, 3);
        $same = $this->noisy($stored, 0.12, 4);
        $this->assertGreaterThan(0.8, Chromaprint::bestMatch(array_slice($same, 0, 400), $stored)['similarity']);
        $other = $this->random(800, 99);
        $this->assertLessThan(0.6, Chromaprint::bestMatch(array_slice($other, 0, 400), $stored)['similarity']);
    }

    public function test_offset_is_found_and_converted_to_a_subtitle_shift(): void
    {
        $stored = $this->random(900, 5);
        $client = array_slice($stored, 40, 500);   // the client's file starts 40 hashes later than the stored one
        $best = Chromaprint::bestMatch($client, $stored);
        $this->assertSame(40, $best['offset']);
        $this->assertSame(-4.95, Chromaprint::shiftSeconds($best['offset']));
    }
}
