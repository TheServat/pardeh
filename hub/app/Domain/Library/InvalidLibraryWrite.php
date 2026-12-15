<?php

namespace App\Domain\Library;

use InvalidArgumentException;

/** A library write that failed a rule the form validation cannot see (clock stamp). Rendered as 422. */
final class InvalidLibraryWrite extends InvalidArgumentException {}
