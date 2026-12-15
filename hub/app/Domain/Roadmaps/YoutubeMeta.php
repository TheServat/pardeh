<?php

namespace App\Domain\Roadmaps;

use App\Domain\Identity\UrlNormalizer;
use App\Models\Video;
use Carbon\CarbonInterval;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Throwable;

/** Parses YouTube links and fetches title/channel (oEmbed) and duration (Data API, when a key is configured). Never throws. */
final class YoutubeMeta
{
    /** @return ?string the 11-character video id from a URL or a bare id */
    public static function id(string $input): ?string
    {
        $input = trim($input);
        if (preg_match('/^[A-Za-z0-9_-]{11}$/', $input)) {
            return $input;
        }
        $n = UrlNormalizer::normalize($input);

        return $n !== null && $n['platform'] === Video::PLATFORM_YOUTUBE ? substr($n['key'], 3) : null;
    }

    public static function thumbnail(string $id): string
    {
        return 'https://i.ytimg.com/vi/'.$id.'/hqdefault.jpg';
    }

    /** @return array{title: ?string, channel: ?string, duration_s: ?int} */
    public function fetch(string $id): array
    {
        $cached = Cache::get('roadmaps:yt:'.$id);
        if (is_array($cached)) {
            return $cached;
        }
        $meta = ['title' => null, 'channel' => null, 'duration_s' => null];
        try {
            $r = Http::timeout(5)->connectTimeout(3)->acceptJson()->get('https://www.youtube.com/oembed', ['url' => 'https://www.youtube.com/watch?v='.$id, 'format' => 'json']);
            if ($r->ok()) {
                $meta['title'] = mb_substr((string) $r->json('title'), 0, 300) ?: null;
                $meta['channel'] = mb_substr((string) $r->json('author_name'), 0, 150) ?: null;
            }
            if (($key = (string) config('services.youtube.key')) !== '') {
                $d = Http::timeout(5)->connectTimeout(3)->get('https://www.googleapis.com/youtube/v3/videos', ['part' => 'contentDetails', 'id' => $id, 'key' => $key]);
                $iso = $d->ok() ? $d->json('items.0.contentDetails.duration') : null;
                if (is_string($iso)) {
                    $meta['duration_s'] = (int) CarbonInterval::make($iso)?->totalSeconds;
                }
            }
        } catch (Throwable) {
            // the editor can type the title and duration by hand
        }
        Cache::put('roadmaps:yt:'.$id, $meta, $meta['title'] === null ? 300 : 86400);   // a failed lookup is retried soon

        return $meta;
    }
}
