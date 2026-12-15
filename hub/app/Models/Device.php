<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Support\Carbon;

/**
 * @property int $id
 * @property int $user_id
 * @property ?int $token_id
 * @property string $name
 * @property string $platform
 * @property ?Carbon $last_sync_at
 * @property ?Carbon $created_at
 */
class Device extends Model
{
    protected $guarded = [];

    protected function casts(): array
    {
        return ['last_sync_at' => 'datetime', 'revoked_at' => 'datetime'];
    }
}
