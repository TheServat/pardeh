<?php

namespace App\Domain\Moderation\Provider;

use RuntimeException;

/** An external layer cannot answer now (timeout, error, budget spent, circuit open). The scan degrades to the layers that work. */
final class ProviderUnavailable extends RuntimeException {}
