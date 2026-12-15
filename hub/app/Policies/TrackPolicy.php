<?php

namespace App\Policies;

use App\Models\Track;
use App\Models\User;

class TrackPolicy
{
    /** Uploading a revision or fork. */
    public function contribute(User $user, Track $track): bool
    {
        return $user->hasVerifiedEmail() && ! $user->isBanned();
    }
}
