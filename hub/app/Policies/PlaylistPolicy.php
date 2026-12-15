<?php

namespace App\Policies;

use App\Models\Playlist;
use App\Models\User;

class PlaylistPolicy
{
    public function create(User $user): bool
    {
        return $user->hasVerifiedEmail() && ! $user->isBanned();
    }

    public function delete(User $user, Playlist $playlist): bool
    {
        return $playlist->user_id === $user->id || $user->isModerator();
    }

    public function view(?User $user, Playlist $playlist): bool
    {
        return $playlist->hidden_at === null || ($user !== null && $user->isModerator());
    }
}
