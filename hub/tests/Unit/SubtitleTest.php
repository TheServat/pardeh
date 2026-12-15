<?php

namespace Tests\Unit;

use App\Domain\Content\CueFormat;
use App\Domain\Content\CuePatch;
use App\Domain\Content\InvalidContent;
use App\Domain\Content\SubtitleParser;
use App\Domain\Content\Wilson;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

class SubtitleTest extends TestCase
{
    public function test_parses_srt_and_vtt_to_the_same_canonical_form(): void
    {
        $srt = "1\r\n00:00:01,500 --> 00:00:03,000\r\n<i>Hello</i> {\\an8}world\r\n\r\n2\r\n00:00:04,000 --> 00:00:05,250\r\nسلام\r\n";
        $vtt = "WEBVTT\n\nintro\n00:01.5 --> 00:03.0\nHello world\n\n00:00:04.000 --> 00:00:05.250 align:start\nسلام\n";
        $this->assertSame(CueFormat::toVtt(SubtitleParser::parse($srt)), CueFormat::toVtt(SubtitleParser::parse($vtt)));
        $this->assertStringContainsString("00:00:01.500 --> 00:00:03.000\nHello world", CueFormat::toVtt(SubtitleParser::parse($srt)));
    }

    public function test_tags_are_stripped(): void
    {
        $cues = SubtitleParser::parse("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n<script>alert(1)</script>Hi &lt;b&gt;x&lt;/b&gt;\n");
        $this->assertSame('alert(1)Hi x', $cues[0][2]);
        $this->assertSame($cues, SubtitleParser::parse(CueFormat::toVtt($cues)));   // canonical form is a fixed point
    }

    /** @return array<string, array{0: string}> */
    public static function invalid(): array
    {
        return [
            'empty' => [''],
            'no cues' => ["WEBVTT\n\nNOTE nothing"],
            'backwards time' => ["WEBVTT\n\n00:00:05.000 --> 00:00:06.000\na\n\n00:00:01.000 --> 00:00:02.000\nb"],
            'end before start' => ["WEBVTT\n\n00:00:05.000 --> 00:00:04.000\na"],
            'bad timestamp' => ["WEBVTT\n\n0:5 --> 1:00\na"],
            'not utf8' => ["WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n\xff\xfe"],
        ];
    }

    #[DataProvider('invalid')]
    public function test_rejects_invalid_files(string $raw): void
    {
        $this->expectException(InvalidContent::class);
        SubtitleParser::parse($raw);
    }

    public function test_size_and_cue_limits(): void
    {
        config(['hub.limits.max_cues' => 3]);
        $raw = "WEBVTT\n";
        foreach (range(1, 4) as $i) {
            $raw .= "\n00:00:0$i.000 --> 00:00:0$i.500\ncue $i\n";
        }
        $this->expectException(InvalidContent::class);
        SubtitleParser::parse($raw);
    }

    public function test_summary_text_has_no_raw_html(): void
    {
        $t = CueFormat::canonicalText("# Title\r\n<script>x</script> text [00:10]  \n");
        $this->assertSame("# Title\nx text [00:10]\n", $t);
    }

    public function test_patch_round_trips_for_edits_insertions_deletions_and_offsets(): void
    {
        $base = [];
        foreach (range(0, 49) as $i) {
            $base[] = [$i * 2000, $i * 2000 + 1500, "line $i"];
        }
        $edited = $base;
        $edited[10][2] = 'changed';
        $edited[11][2] = 'changed too';
        $inserted = array_merge(array_slice($base, 0, 20), [[40100, 40900, 'new']], array_slice($base, 20));
        $deleted = array_merge(array_slice($base, 0, 5), array_slice($base, 8));
        $shifted = array_map(fn ($c) => [$c[0] + 2500, $c[1] + 2500, $c[2]], $base);
        $shiftedEdit = $shifted;
        $shiftedEdit[3][2] = 'x';
        $cases = ['edited' => $edited, 'inserted' => $inserted, 'deleted' => $deleted, 'shifted' => $shifted, 'shifted+edit' => $shiftedEdit, 'same' => $base, 'tiny' => [[0, 1, 'z']]];
        foreach ($cases as $name => $child) {
            $patch = CuePatch::diff($base, $child);
            $this->assertSame($child, CuePatch::apply($base, $patch), $name);
        }
        $this->assertLessThan(strlen(CueFormat::toVtt($base)) * 0.2, strlen(json_encode(CuePatch::diff($base, $edited))));
        $this->assertLessThan(120, strlen(json_encode(CuePatch::diff($base, $shifted))));
    }

    public function test_wilson_orders_by_confidence_not_just_average(): void
    {
        $this->assertSame(0.0, Wilson::score(0, 0));
        $this->assertGreaterThan(Wilson::score(2, 10), Wilson::score(200, 900));   // 4.5 avg over 200 beats 5.0 over 2
        $this->assertGreaterThan(Wilson::score(10, 30), Wilson::score(10, 40));
        $this->assertLessThanOrEqual(1.0, Wilson::score(1000, 5000));
    }
}
