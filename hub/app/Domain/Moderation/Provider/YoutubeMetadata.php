<?php

namespace App\Domain\Moderation\Provider;

use App\Domain\Moderation\Finding;
use App\Domain\Moderation\Rules;
use App\Domain\Moderation\Subject;
use Illuminate\Support\Facades\Cache;

/**
 * Layer 3 for videos: YouTube Data API v3 metadata (category, age restriction, made for kids), cached for a week.
 * Only the public video id is sent.
 */
final class YoutubeMetadata implements Classifier
{
    /** Category ids that suggest political content: 25 News & Politics, 29 Nonprofits & Activism. */
    private const POLITICAL = ['25', '29'];

    public function name(): string
    {
        return 'youtube';
    }

    public function enabled(): bool
    {
        return (string) config('moderation.youtube.key') !== '' && Rules::layerEnabled('youtube');
    }

    /** @return array{category_id: ?string, age_restricted: bool, made_for_kids: ?bool}|null */
    public function metadata(string $ytId): ?array
    {
        $key = 'moderation:yt:'.$ytId;
        $cached = Cache::get($key);
        if (is_array($cached)) {
            return $cached['meta'];
        }
        $cfg = config('moderation.youtube');
        $res = Guard::call('youtube', fn ($http) => $http->get(rtrim((string) $cfg['base_url'], '/').'/videos', ['part' => 'snippet,contentDetails,status', 'id' => $ytId, 'key' => $cfg['key']]));
        $item = $res->json('items.0');
        $meta = is_array($item) ? [
            'category_id' => isset($item['snippet']['categoryId']) ? (string) $item['snippet']['categoryId'] : null,
            'age_restricted' => ($item['contentDetails']['contentRating']['ytRating'] ?? null) === 'ytAgeRestricted',
            'made_for_kids' => isset($item['status']['madeForKids']) ? (bool) $item['status']['madeForKids'] : null,
        ] : null;
        Cache::put($key, ['meta' => $meta], $meta === null ? 600 : (int) $cfg['cache_hours'] * 3600);

        return $meta;
    }

    public function classify(Subject $subject): array
    {
        if ($subject->type !== 'video' || $subject->youtubeId === null) {
            return [];
        }
        $meta = $this->metadata($subject->youtubeId);
        if ($meta === null) {
            return [];
        }
        $out = [];
        if (in_array($meta['category_id'], self::POLITICAL, true)) {
            $out[] = new Finding('political', 0.6, 'youtube', 'youtube-v3', ['youtube_category' => $meta['category_id']]);
        }
        if ($meta['age_restricted']) {
            $out[] = new Finding('adult', 0.6, 'youtube', 'youtube-v3', ['age_restricted' => true]);
        }

        return $out;
    }
}
