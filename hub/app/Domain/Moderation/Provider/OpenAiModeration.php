<?php

namespace App\Domain\Moderation\Provider;

use App\Domain\Moderation\Finding;
use App\Domain\Moderation\Rules;
use App\Domain\Moderation\Subject;

/**
 * OpenAI's moderation endpoint (omni-moderation, free to use): sexual content, hate, harassment, violence. It cannot judge
 * "political" or "irrelevant", the LLM classifier does that. Sends the title and the bounded excerpt only.
 */
final class OpenAiModeration implements Classifier
{
    private const MAP = ['sexual' => 'adult', 'sexual/minors' => 'adult', 'hate' => 'abuse', 'hate/threatening' => 'abuse', 'harassment' => 'abuse', 'harassment/threatening' => 'abuse', 'violence' => 'abuse', 'violence/graphic' => 'abuse'];

    public function name(): string
    {
        return 'openai';
    }

    public function enabled(): bool
    {
        return (string) config('moderation.openai.key') !== '' && Rules::layerEnabled('openai');
    }

    public function classify(Subject $subject): array
    {
        $text = $subject->excerpt();
        if ($text === '') {
            return [];
        }
        $cfg = config('moderation.openai');
        $res = Guard::call('openai', fn ($http) => $http->withToken((string) $cfg['key'])->post(rtrim((string) $cfg['base_url'], '/').'/moderations', ['model' => $cfg['model'], 'input' => $text]));
        $scores = (array) ($res->json('results.0.category_scores') ?? []);
        $best = [];
        foreach (self::MAP as $category => $target) {
            $score = (float) ($scores[$category] ?? 0);
            if ($score >= (float) $cfg['min_score'] && $score > ($best[$target]['score'] ?? 0)) {
                $best[$target] = ['score' => $score, 'from' => $category];
            }
        }
        $out = [];
        foreach ($best as $target => $b) {
            $out[] = new Finding($target, round($b['score'], 3), 'openai', (string) $cfg['model'], ['category' => $b['from']]);
        }

        return $out;
    }
}
