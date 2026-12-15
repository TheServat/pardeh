<?php

namespace App\Social;

use RuntimeException;

/** A refused social action. `$key` is a lang key (community.err_*) the controller shows. */
final class SocialException extends RuntimeException
{
    public function __construct(public readonly string $key)
    {
        parent::__construct($key);
    }
}
