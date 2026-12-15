<?php

namespace App\Social;

/** No roadmaps installed. */
final class NullRoadmapSource implements RoadmapSource
{
    public function published(int $roadmapId): ?array
    {
        return null;
    }

    public function learners(int $roadmapId): array
    {
        return [];
    }

    public function visibleIds(): array
    {
        return [];
    }
}
