<?php

namespace App\Domain\Roadmaps;

use App\Models\User;

final class AllowAllModeration implements RoadmapModeration
{
    public function check(array $texts, User $author): array
    {
        return ['verdict' => 'allow', 'reason' => null];
    }
}
