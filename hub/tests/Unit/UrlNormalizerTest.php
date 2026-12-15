<?php

namespace Tests\Unit;

use App\Domain\Identity\UrlNormalizer;
use App\Models\Video;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

class UrlNormalizerTest extends TestCase
{
    /** @return array<string, array{0: string, 1: string}> */
    public static function youtube(): array
    {
        $id = 'dQw4w9WgXcQ';

        return [
            'watch' => ["https://www.youtube.com/watch?v=$id&t=42s&list=PL1", "yt:$id"],
            'mobile' => ["https://m.youtube.com/watch?v=$id", "yt:$id"],
            'short link' => ["https://youtu.be/$id?si=abc", "yt:$id"],
            'shorts' => ["https://www.youtube.com/shorts/$id", "yt:$id"],
            'embed' => ["https://www.youtube.com/embed/$id", "yt:$id"],
            'nocookie' => ["https://www.youtube-nocookie.com/embed/$id", "yt:$id"],
            'music' => ["https://music.youtube.com/watch?v=$id", "yt:$id"],
            'live' => ["http://youtube.com/live/$id", "yt:$id"],
        ];
    }

    #[DataProvider('youtube')]
    public function test_youtube_forms_share_one_key(string $url, string $key): void
    {
        $n = UrlNormalizer::normalize($url);
        $this->assertSame(Video::PLATFORM_YOUTUBE, $n['platform']);
        $this->assertSame($key, $n['key']);
    }

    public function test_other_platforms(): void
    {
        $this->assertSame('aparat:abc12', UrlNormalizer::normalize('https://www.aparat.com/v/abc12?playlist=1')['key']);
        $this->assertSame('aparat:xyz', UrlNormalizer::normalize('https://www.aparat.com/video/video/embed/videohash/xyz/vt/frame')['key']);
        $this->assertSame('vimeo:123456', UrlNormalizer::normalize('https://player.vimeo.com/video/123456')['key']);
        $this->assertSame('vimeo:123456', UrlNormalizer::normalize('https://vimeo.com/channels/staff/123456')['key']);
        $this->assertSame('dm:x8abc', UrlNormalizer::normalize('https://www.dailymotion.com/video/x8abc_title')['key']);
        $this->assertSame('dm:x8abc', UrlNormalizer::normalize('https://dai.ly/x8abc')['key']);
    }

    public function test_generic_urls_are_canonicalised(): void
    {
        $a = UrlNormalizer::normalize('HTTPS://www.Example.com:443/a//b/?utm_source=x&b=2&a=1#frag');
        $b = UrlNormalizer::normalize('http://example.com/a/b?a=1&b=2');
        $this->assertSame($a['key'], $b['key']);
        $this->assertSame(Video::PLATFORM_OTHER, $a['platform']);
    }

    public function test_rejects_garbage(): void
    {
        $this->assertNull(UrlNormalizer::normalize('javascript:alert(1)'));
        $this->assertNull(UrlNormalizer::normalize('https://youtube.com/watch?v=short'));
        $this->assertNull(UrlNormalizer::normalize(''));
    }

    public function test_long_keys_are_hashed_to_fit_the_column(): void
    {
        $n = UrlNormalizer::normalize('https://example.com/'.str_repeat('a', 400));
        $this->assertLessThanOrEqual(190, strlen($n['key']));
    }
}
