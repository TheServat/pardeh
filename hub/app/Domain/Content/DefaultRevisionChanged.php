<?php

namespace App\Domain\Content;

/** Fired (inside the transaction) whenever a track's default revision changes; the search index follows it. */
final class DefaultRevisionChanged
{
    public function __construct(public readonly int $trackId) {}
}
