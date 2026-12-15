<?php

namespace App\Domain\Moderation;

/**
 * Whole-word matching of term lists against normalised text. A term matches a token (or a run of tokens) exactly, or the
 * token with a common inflection suffix, so "porn" never hits "Pornsak" or "corny" and "پورن" never hits "پورنگ".
 */
final class TermMatcher
{
    /** Persian and English inflections accepted after a term's last word. */
    private const SUFFIXES = ['ها', 'های', 'ان', 'ی', 'ای', 'تر', 'ترین', 'ام', 'ات', 'اش', 'es', 's', 'ed', 'ing', 'er', 'ers'];

    private const WEIGHT = [1 => 0.35, 2 => 0.65, 3 => 0.9];

    /** @var list<array{category: string, term: string, tokens: list<string>, weight: int}> */
    private array $terms = [];

    /** @var array<string, list<int>> */
    private array $single = [];

    /** @var array<string, list<int>> */
    private array $multi = [];

    /** @param  iterable<object{category: string, term: string, weight: int}>  $rows */
    public function __construct(iterable $rows)
    {
        foreach ($rows as $row) {
            $tokens = TextNormalizer::tokens(TextNormalizer::fold((string) $row->term));
            if ($tokens === []) {
                continue;
            }
            $i = count($this->terms);
            $this->terms[] = ['category' => (string) $row->category, 'term' => (string) $row->term, 'tokens' => $tokens, 'weight' => max(1, min(3, (int) $row->weight))];
            if (count($tokens) === 1) {
                $this->single[$tokens[0]][] = $i;
            } else {
                $this->multi[$tokens[0]][] = $i;
            }
        }
    }

    /**
     * @return array{scores: array<string, float>, evidence: array<string, list<array{term: string, view: string, snippet: string}>>}
     */
    public function match(string $text, int $maxEvidence = 4): array
    {
        $hits = [];
        foreach (TextNormalizer::views($text) as $view => $tokens) {
            foreach ($tokens as $pos => $token) {
                foreach ($this->candidates($token, $tokens, $pos) as $i) {
                    $hits[$i] ??= ['view' => $view, 'snippet' => implode(' ', array_slice($tokens, max(0, $pos - 4), count($this->terms[$i]['tokens']) + 8))];
                }
            }
        }
        $keep = [];
        $evidence = [];
        foreach ($hits as $i => $hit) {
            $t = $this->terms[$i];
            $keep[$t['category']][] = self::WEIGHT[$t['weight']];
            if (count($evidence[$t['category']] ?? []) < $maxEvidence) {
                $evidence[$t['category']][] = ['term' => $t['term'], 'view' => $hit['view'], 'snippet' => mb_substr($hit['snippet'], 0, 120)];
            }
        }
        $scores = [];
        foreach ($keep as $category => $weights) {
            $scores[$category] = round(1 - array_reduce($weights, fn (float $miss, float $w) => $miss * (1 - $w), 1.0), 3);
        }

        return ['scores' => $scores, 'evidence' => $evidence];
    }

    /** @param list<string> $tokens @return list<int> indexes of terms matching at `$pos` */
    private function candidates(string $token, array $tokens, int $pos): array
    {
        $found = [];
        foreach ($this->stems($token) as $stem) {
            foreach ($this->single[$stem] ?? [] as $i) {
                $found[] = $i;
            }
        }
        foreach ($this->multi[$token] ?? [] as $i) {
            $want = $this->terms[$i]['tokens'];
            $last = count($want) - 1;
            for ($k = 1; $k <= $last; $k++) {
                $have = $tokens[$pos + $k] ?? null;
                if ($have === null || ($k < $last ? $have !== $want[$k] : ! in_array($want[$k], $this->stems($have), true))) {
                    continue 2;
                }
            }
            $found[] = $i;
        }

        return $found;
    }

    /** The token itself and the token without one accepted suffix. @return list<string> */
    private function stems(string $token): array
    {
        $stems = [$token];
        foreach (self::SUFFIXES as $suffix) {
            if (mb_strlen($token) > mb_strlen($suffix) + 1 && str_ends_with($token, $suffix)) {
                $stems[] = mb_substr($token, 0, mb_strlen($token) - mb_strlen($suffix));
            }
        }

        return $stems;
    }
}
