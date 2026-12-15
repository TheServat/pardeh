<?php

namespace App\Domain\Roadmaps;

/** Dispatched after a roadmap goes from draft to published (the contributor leaderboard listens to this after the merge). */
final class RoadmapPublished
{
    public function __construct(public readonly int $roadmapId, public readonly ?int $authorId, public readonly string $origin) {}
}
