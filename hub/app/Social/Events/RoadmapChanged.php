<?php

namespace App\Social\Events;

/** Dispatch after a roadmap is published, updated, hidden, unpublished or deleted (and when a learner starts or completes it). */
final class RoadmapChanged
{
    public function __construct(public readonly int $roadmapId) {}
}
