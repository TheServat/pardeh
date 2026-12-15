<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/**
 * @property int $id
 * @property int $track_id
 * @property ?int $parent_id
 * @property ?int $user_id
 * @property bool $is_snapshot
 * @property int $depth
 * @property string $blob_sha
 * @property string $content_hash
 * @property int $size
 * @property int $stars_count
 * @property int $stars_sum
 * @property float $score
 * @property ?array<string, mixed> $meta
 */
class Revision extends Model
{
    public const UPDATED_AT = null;

    protected $guarded = [];

    protected function casts(): array
    {
        return ['meta' => 'array', 'is_snapshot' => 'bool', 'hidden_at' => 'datetime'];
    }

    /** @return BelongsTo<Track, $this> */
    public function track(): BelongsTo
    {
        return $this->belongsTo(Track::class);
    }

    /** @return BelongsTo<User, $this> */
    public function author(): BelongsTo
    {
        return $this->belongsTo(User::class, 'user_id');
    }
}
