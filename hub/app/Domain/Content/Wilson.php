<?php

namespace App\Domain\Content;

final class Wilson
{
    /** Lower bound of the Wilson interval for star votes (1..5 mapped onto 0..1). 0 when there are no votes. */
    public static function score(int $count, int $sum, float $z = 1.96): float
    {
        if ($count <= 0) {
            return 0.0;
        }
        $p = max(0.0, min(1.0, ($sum / $count - 1) / 4));
        $z2 = $z * $z;

        return ($p + $z2 / (2 * $count) - $z * sqrt(($p * (1 - $p) + $z2 / (4 * $count)) / $count)) / (1 + $z2 / $count);
    }
}
