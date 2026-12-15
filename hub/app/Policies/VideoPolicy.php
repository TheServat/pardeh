<?php

namespace App\Policies;

use App\Models\User;
use App\Models\Video;

class VideoPolicy
{
    public function view(?User $user, Video $video): bool
    {
        return $video->hidden_at === null || ($user !== null && $user->isModerator());
    }

    /** Registering a video or uploading for it. */
    public function contribute(User $user): bool
    {
        return $user->hasVerifiedEmail() && ! $user->isBanned();
    }

    public function hide(User $user, Video $video): bool
    {
        return $user->isModerator();
    }
}
