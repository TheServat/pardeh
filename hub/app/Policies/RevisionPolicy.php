<?php

namespace App\Policies;

use App\Models\Revision;
use App\Models\User;

class RevisionPolicy
{
    /** Rating: a verified, non-banned user, never on their own revision (anti-farming). */
    public function vote(User $user, Revision $revision): bool
    {
        return $user->hasVerifiedEmail() && ! $user->isBanned() && $revision->user_id !== $user->id && $revision->hidden_at === null;
    }

    public function hide(User $user, Revision $revision): bool
    {
        return $user->isModerator();
    }

    public function view(?User $user, Revision $revision): bool
    {
        return $revision->hidden_at === null || ($user !== null && $user->isModerator());
    }
}
