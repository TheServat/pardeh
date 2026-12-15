<?php

namespace App\Domain\Roadmaps;

use RuntimeException;

/** Someone else saved the roadmap (or the category tree) after the editor loaded it. */
final class VersionConflict extends RuntimeException
{
    public function __construct(public readonly int $currentVersion)
    {
        parent::__construct('conflict');
    }
}
