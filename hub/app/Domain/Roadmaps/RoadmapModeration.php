<?php

namespace App\Domain\Roadmaps;

use App\Models\User;

/**
 * Seam for the moderation pipeline (term lists, optional AI). The moderation module binds its own implementation of
 * this interface in the container after the merge; until then AllowAllModeration is used.
 * `check` receives every piece of user text of a community roadmap and answers allow, hold (unpublish for review) or reject.
 */
interface RoadmapModeration
{
    /**
     * @param  list<string>  $texts
     * @return array{verdict: 'allow'|'hold'|'reject', reason: ?string}
     */
    public function check(array $texts, User $author): array;
}
