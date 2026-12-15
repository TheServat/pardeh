<?php

namespace App\Domain\Moderation;

use RuntimeException;

/** Another moderator got there first: the item is no longer in the state this moderator saw. */
final class StateChanged extends RuntimeException {}
