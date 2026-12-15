<?php

namespace App\Domain\Moderation;

use App\Domain\Profile\ConfiguredTermScreen;
use App\Domain\Profile\TermScreen;
use App\Domain\Profile\Username;

/**
 * Usernames are checked against the staff-managed moderation term lists (any listed category, any weight: a name has no context
 * to excuse a match) on top of the configured blocked terms. A username is one token, so the separators and lookalike digits that
 * the uniqueness key removes are also tried as spaces/letters through the normal matcher.
 */
final class UsernameTermScreen implements TermScreen
{
    public function __construct(private readonly ConfiguredTermScreen $configured) {}

    public function blocks(string $text): bool
    {
        if ($this->configured->blocks($text)) {
            return true;
        }
        $variants = [$text, str_replace(['.', '_'], ' ', $text), preg_replace('/(?<=[a-z])(?=[A-Z])/', ' ', $text) ?? $text];
        foreach (array_unique($variants) as $v) {
            if (Rules::matcher()->match($v)['scores'] !== []) {
                return true;
            }
        }

        return false;
    }
}
