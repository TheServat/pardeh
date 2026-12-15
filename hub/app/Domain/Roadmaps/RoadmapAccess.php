<?php

namespace App\Domain\Roadmaps;

use App\Models\User;

/** Who may do what. Official roadmaps belong to admins; community roadmaps to their author; moderators may hide. */
final class RoadmapAccess
{
    public static function canEdit(User $u, object $r): bool
    {
        if ($u->isBanned()) {
            return false;
        }

        return $u->isAdmin() || ($r->origin === 'community' && $r->created_by !== null && (int) $r->created_by === $u->id);
    }

    public static function canModerate(User $u): bool
    {
        return $u->isModerator() && ! $u->isBanned();
    }

    public static function assertEdit(User $u, object $r): void
    {
        if (! self::canEdit($u, $r)) {
            throw new RoadmapForbidden('edit');
        }
    }

    public static function assertAdmin(User $u): void
    {
        if (! $u->isAdmin() || $u->isBanned()) {
            throw new RoadmapForbidden('admin');
        }
    }
}
