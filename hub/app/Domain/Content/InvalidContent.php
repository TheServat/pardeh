<?php

namespace App\Domain\Content;

use RuntimeException;

/** Uploaded content failed server-side validation (maps to HTTP 422). */
final class InvalidContent extends RuntimeException {}
