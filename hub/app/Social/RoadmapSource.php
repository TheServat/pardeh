<?php

namespace App\Social;

/**
 * What the leaderboard needs to know about learning roadmaps, implemented by the roadmaps feature after the merge (bind it in
 * a service provider: `$this->app->bind(RoadmapSource::class, MyRoadmaps::class)`), and announced with the RoadmapChanged event.
 * Until then the Null implementation says "no roadmaps" and nothing is scored.
 */
interface RoadmapSource
{
    /** @return array{owner: int, lessons: int, day: string}|null null when unknown, hidden, unpublished or deleted; `day` is the Tehran publish date (Y-m-d), `lessons` counts real lessons only */
    public function published(int $roadmapId): ?array;

    /** Learners other than the owner. @return list<array{user: int, kind: string, day: string}> kind is "start" or "complete" */
    public function learners(int $roadmapId): array;

    /** Ids of every currently visible, published roadmap. @return list<int> */
    public function visibleIds(): array;
}
