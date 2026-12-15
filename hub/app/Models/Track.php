<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Database\Eloquent\Relations\HasMany;

/**
 * @property int $id
 * @property int $video_id
 * @property string $language
 * @property int $kind
 * @property ?int $default_revision_id
 * @property ?string $cache_blob
 */
class Track extends Model
{
    public const SUBTITLE = 1;

    public const SUMMARY = 2;

    public const CHAPTERS = 3;

    public const GLOSSARY = 4;

    public const KINDS = ['subtitle' => self::SUBTITLE, 'summary' => self::SUMMARY, 'chapters' => self::CHAPTERS, 'glossary' => self::GLOSSARY];

    protected $guarded = [];

    /** @return BelongsTo<Video, $this> */
    public function video(): BelongsTo
    {
        return $this->belongsTo(Video::class);
    }

    /** @return HasMany<Revision, $this> */
    public function revisions(): HasMany
    {
        return $this->hasMany(Revision::class);
    }

    public function kindName(): string
    {
        return (string) array_search($this->kind, self::KINDS, true);
    }
}
