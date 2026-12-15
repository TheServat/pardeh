<?php

namespace App\Domain\Content;

/**
 * Cue-level patch of a child against its parent: a global time offset `o`, `p` unchanged leading cues,
 * `s` unchanged trailing cues, and for the middle either `ch` (changed cues by index) or `m` (replacement block).
 * diff() verifies apply() reproduces the child exactly, so a patch can never silently corrupt a revision.
 */
final class CuePatch
{
    /**
     * @param  list<array{0: int, 1: int, 2: string}>  $parent
     * @param  list<array{0: int, 1: int, 2: string}>  $child
     * @return array<string, mixed>
     */
    public static function diff(array $parent, array $child): array
    {
        $offsets = [0];
        if ($parent !== [] && $child !== [] && $child[0][0] !== $parent[0][0]) {
            $offsets[] = $child[0][0] - $parent[0][0];
        }
        $best = null;
        $bestSize = PHP_INT_MAX;
        foreach ($offsets as $o) {
            $patch = self::build(self::shift($parent, $o), $child, $o);
            if (self::apply($parent, $patch) !== $child) {
                continue;
            }
            $size = strlen(json_encode($patch, JSON_UNESCAPED_UNICODE) ?: '');
            if ($size < $bestSize) {
                [$best, $bestSize] = [$patch, $size];
            }
        }

        return $best ?? ['o' => 0, 'p' => 0, 's' => 0, 'm' => $child];
    }

    /**
     * @param  list<array{0: int, 1: int, 2: string}>  $parent
     * @param  array<string, mixed>  $patch
     * @return list<array{0: int, 1: int, 2: string}>
     */
    public static function apply(array $parent, array $patch): array
    {
        $base = self::shift($parent, (int) $patch['o']);
        $p = (int) $patch['p'];
        $s = (int) $patch['s'];
        $head = array_slice($base, 0, $p);
        $tail = $s > 0 ? array_slice($base, -$s) : [];
        if (isset($patch['m'])) {
            $mid = $patch['m'];
        } else {
            $mid = array_slice($base, $p, count($base) - $p - $s);
            foreach ($patch['ch'] as [$i, $cue]) {
                $mid[$i] = $cue;
            }
        }

        return array_values([...$head, ...$mid, ...$tail]);
    }

    /**
     * @param  list<array{0: int, 1: int, 2: string}>  $base
     * @param  list<array{0: int, 1: int, 2: string}>  $child
     * @return array<string, mixed>
     */
    private static function build(array $base, array $child, int $offset): array
    {
        $nb = count($base);
        $nc = count($child);
        $p = 0;
        while ($p < $nb && $p < $nc && $base[$p] === $child[$p]) {
            $p++;
        }
        $s = 0;
        while ($s < $nb - $p && $s < $nc - $p && $base[$nb - 1 - $s] === $child[$nc - 1 - $s]) {
            $s++;
        }
        $midB = array_slice($base, $p, $nb - $p - $s);
        $midC = array_slice($child, $p, $nc - $p - $s);
        $replace = ['o' => $offset, 'p' => $p, 's' => $s, 'm' => $midC];
        if (count($midB) !== count($midC)) {
            return $replace;
        }
        $changes = [];
        foreach ($midC as $i => $cue) {
            if ($cue !== $midB[$i]) {
                $changes[] = [$i, $cue];
            }
        }
        $byIndex = ['o' => $offset, 'p' => $p, 's' => $s, 'ch' => $changes];

        return strlen(json_encode($byIndex, JSON_UNESCAPED_UNICODE) ?: '') <= strlen(json_encode($replace, JSON_UNESCAPED_UNICODE) ?: '') ? $byIndex : $replace;
    }

    /**
     * @param  list<array{0: int, 1: int, 2: string}>  $cues
     * @return list<array{0: int, 1: int, 2: string}>
     */
    private static function shift(array $cues, int $offset): array
    {
        if ($offset === 0) {
            return $cues;
        }

        return array_map(fn (array $c) => [max(0, $c[0] + $offset), max(0, $c[1] + $offset), $c[2]], $cues);
    }
}
