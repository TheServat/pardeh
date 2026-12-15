<?php

namespace App\Domain\Library;

use RuntimeException;

/** The user's private library is full (config hub.library.quota_bytes). */
final class LibraryQuotaExceeded extends RuntimeException {}
