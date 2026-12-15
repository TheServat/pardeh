<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

/**
 * @property int $id
 * @property string $title
 * @property ?string $channel
 * @property ?int $duration_s
 * @property int $platform
 */
class Video extends Model
{
    public const PLATFORM_OTHER = 0;

    public const PLATFORM_YOUTUBE = 1;

    public const PLATFORM_APARAT = 2;

    public const PLATFORM_VIMEO = 3;

    public const PLATFORM_DAILYMOTION = 4;

    public const PLATFORM_FILE = 5;

    protected $guarded = [];

    protected function casts(): array
    {
        return ['hidden_at' => 'datetime', 'has_subtitle' => 'bool', 'has_summary' => 'bool'];
    }

    /** @return HasMany<Track, $this> */
    public function tracks(): HasMany
    {
        return $this->hasMany(Track::class);
    }

    /** @return HasMany<VideoIdentifier, $this> */
    public function identifiers(): HasMany
    {
        return $this->hasMany(VideoIdentifier::class);
    }
}
