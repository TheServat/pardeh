<?php

namespace App\Domain\Moderation\Provider;

use App\Domain\Moderation\Finding;
use App\Domain\Moderation\Subject;

/** An optional layer that scores a subject with an external service. Implementations send only `Subject::excerpt()`. */
interface Classifier
{
    /** Short stable name, also the flag `source` and the budget key: openai | llm | youtube. */
    public function name(): string;

    /** Configured in .env and not switched off by an admin. */
    public function enabled(): bool;

    /** @return list<Finding> @throws ProviderUnavailable */
    public function classify(Subject $subject): array;
}
