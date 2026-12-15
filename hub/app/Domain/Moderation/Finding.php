<?php

namespace App\Domain\Moderation;

/** One suspected problem found by a layer: not a decision, only a candidate for the review queue. */
final class Finding
{
    /** @param  array<string, mixed>  $evidence */
    public function __construct(
        public readonly string $category,
        public readonly float $score,
        public readonly string $source,
        public readonly string $model,
        public readonly array $evidence = [],
    ) {}
}
