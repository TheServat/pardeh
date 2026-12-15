<?php

namespace App\Social;

use App\Models\User;
use App\Models\Video;
use Illuminate\Support\Facades\Gate;

/** Who may act and on what. Uses the same "contribute" rule as uploads (verified, not banned), so one policy governs both. */
final class Guard
{
    public static function user(User $user): void
    {
        if (! Gate::forUser($user)->allows('contribute', Video::class)) {
            throw new SocialException('not_allowed');
        }
    }

    public static function subject(string $type, int $id): void
    {
        if (! Registry::visible($type, $id)) {
            throw new SocialException('not_found');
        }
    }
}
