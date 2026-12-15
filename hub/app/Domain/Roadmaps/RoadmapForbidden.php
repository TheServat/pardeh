<?php

namespace App\Domain\Roadmaps;

use RuntimeException;

/** The actor may not do this. */
final class RoadmapForbidden extends RuntimeException {}
