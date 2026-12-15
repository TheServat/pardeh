<?php

namespace App\Domain\Roadmaps;

use RuntimeException;

/** Invalid input or a business rule; the message is a key under learn.error.* in the lang files. */
final class RoadmapInvalid extends RuntimeException
{
    /** @param  array<string, mixed>  $params */
    public function __construct(string $key, public readonly array $params = [])
    {
        parent::__construct($key);
    }
}
