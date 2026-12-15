<?php

namespace App\Domain\Roadmaps;

use App\Domain\Moderation\Rules;
use App\Models\User;

/**
 * The roadmap editor's moderation seam, backed by the staff-managed term lists of the moderation module (layer 1, no network):
 * a strong match in the automatic-hide band is refused outright, any other match holds the roadmap for review. The AI layers run
 * afterwards through the queued scanner (ScanContent), which flags or auto-hides without blocking the author's save.
 */
final class ScannerRoadmapModeration implements RoadmapModeration
{
    public function check(array $texts, User $author): array
    {
        if ($texts === []) {
            return ['verdict' => 'allow', 'reason' => null];
        }
        $scores = Rules::matcher()->match(implode("\n", $texts))['scores'];
        $hits = array_filter($scores, fn (float $s) => $s >= (float) config('moderation.min_score'));
        if ($hits === []) {
            return ['verdict' => 'allow', 'reason' => null];
        }
        $reason = implode(', ', array_keys($hits));

        return ['verdict' => max($hits) >= Rules::autoHideThreshold() ? 'reject' : 'hold', 'reason' => $reason];
    }
}
