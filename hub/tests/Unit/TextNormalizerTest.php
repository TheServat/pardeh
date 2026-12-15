<?php

namespace Tests\Unit;

use App\Domain\Moderation\TermMatcher;
use App\Domain\Moderation\TextNormalizer;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

class TextNormalizerTest extends TestCase
{
    private function matcher(): TermMatcher
    {
        $rows = [['adult', 'sex', 3], ['adult', 'porn', 3], ['adult', 'سکس', 3], ['adult', 'پورن', 3], ['adult', 'sex tape', 3], ['political', 'انتخابات', 2], ['irrelevant', 'buy followers', 3]];

        return new TermMatcher(array_map(fn ($r) => (object) ['category' => $r[0], 'term' => $r[1], 'weight' => $r[2]], $rows));
    }

    /** @return array<string, array{string, string}> */
    public static function evasions(): array
    {
        return [
            'plain' => ['this has sex in it', 'sex'],
            'upper case' => ['SEX!!!', 'sex'],
            'spaced letters' => ['s e x', 'sex'],
            'dotted letters' => ['watch s.e.x tape', 'sex'],
            'dashed letters' => ['p-o-r-n here', 'porn'],
            'stretched' => ['seeeex and pooooorn', 'sex'],
            'leet 3' => ['s3x', 'sex'],
            'leet 0' => ['free p0rn', 'porn'],
            'leet symbols' => ['p0rn and $ex', 'porn'],
            'plural suffix' => ['too many porns', 'porn'],
            'multi word' => ['a leaked sex   tape here', 'sex'],
            'persian plain' => ['این فیلم سکس دارد', 'سکس'],
            'arabic kaf' => ['سكس', 'سکس'],
            'tatweel' => ['سـکـس', 'سکس'],
            'zwnj inside' => ["س\u{200C}ک\u{200C}س", 'سکس'],
            'zero width' => ["پو\u{200B}رن", 'پورن'],
            'diacritics' => ["پُورْن", 'پورن'],
            'persian spaced' => ['س ک س', 'سکس'],
            'persian dotted' => ['پ.و.ر.ن', 'پورن'],
            'persian plural' => ['سکس‌ها', 'سکس'],
            'arabic yeh in term' => ['انتخابات', 'انتخابات'],
            'spam phrase' => ['Please BUY  followers now', 'buy followers'],
        ];
    }

    #[DataProvider('evasions')]
    public function test_evasions_are_caught(string $text, string $term): void
    {
        $r = $this->matcher()->match($text);
        $found = array_merge(...array_values(array_map(fn ($list) => array_column($list, 'term'), $r['evidence'])));
        $this->assertContains($term, $found, $text);
    }

    /** @return array<string, array{string}> */
    public static function innocent(): array
    {
        return [['Essex county'], ['Middlesex hospital'], ['sussex'], ['the sextant'], ['Scunthorpe'], ['sexton'], ['a corny joke'], ['پورنگ'], ['سکسکه'], ['hello world'],
            ['call 2024 3 4 5 now'], ['a b c is easy'], ['انتخاب بهترین'], ['The 3 amigos'], ['we ate pasta']];
    }

    #[DataProvider('innocent')]
    public function test_false_positives_are_avoided(string $text): void
    {
        $this->assertSame([], $this->matcher()->match($text)['scores'], $text);
    }

    public function test_scores_combine_distinct_terms_only(): void
    {
        $one = $this->matcher()->match('porn')['scores']['adult'];
        $repeat = $this->matcher()->match('porn porn porn')['scores']['adult'];
        $two = $this->matcher()->match('porn and sex')['scores']['adult'];
        $this->assertSame($one, $repeat);
        $this->assertGreaterThan($one, $two);
        $this->assertLessThanOrEqual(1.0, $two);
    }

    public function test_fold_unifies_persian_text(): void
    {
        $this->assertSame('کی', TextNormalizer::fold("كي"));
        $this->assertSame('123', TextNormalizer::fold('۱۲٣'));
        $this->assertSame(['می', 'خواهم'], TextNormalizer::tokens('می خواهم'));
    }
}
