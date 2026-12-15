<?php

namespace Tests\Unit;

use App\Domain\Roadmaps\Markdown;
use App\Domain\Roadmaps\Text;
use PHPUnit\Framework\TestCase;

class RoadmapTextTest extends TestCase
{
    public function test_arabic_letters_zwnj_tatweel_diacritics_and_digits_are_folded(): void
    {
        $this->assertSame(Text::normalize('كتاب'), Text::normalize('کتاب'));
        $this->assertSame('علی', Text::normalize('عَلـي'));
        $this->assertSame(Text::normalize('می‌خواهم'), Text::normalize('میخواهم'));
        $this->assertSame('کلاس 12 و 34', Text::normalize('کلاس ۱۲ و ٣٤'));
        $this->assertSame('hello world', Text::normalize('  Hello,   WORLD!! '));
    }

    public function test_half_space_is_also_indexed_as_a_space(): void
    {
        $this->assertSame('نرمافزار نرم افزار', Text::index('نرم‌افزار'));
        $this->assertSame('python', Text::index('Python'));
    }

    public function test_technical_names_keep_their_meaning(): void
    {
        $this->assertSame('cpp csharp nodejs dotnet', Text::normalize('C++ C# Node.js .NET'));
        $this->assertSame('جاواسکریپت', Text::normalize('جاوااسکریپت'));
    }

    public function test_trigram_similarity_ranks_typos_above_unrelated_words(): void
    {
        $this->assertGreaterThan(0.5, Text::similarity('pyton', 'python'));
        $this->assertLessThan(0.2, Text::similarity('pyton', 'guitar'));
        $this->assertSame(1.0, Text::similarity('پایتون', 'پایتون'));
    }

    public function test_markdown_is_safe(): void
    {
        $html = Markdown::render("# Hi\n\n<script>alert(1)</script>\n\n[ok](https://example.com/a) [bad](javascript:alert(1)) [http](http://example.com)\n\n![img](https://x.test/a.png)\n\n```js\nconst a = 1;\n```");
        $this->assertStringNotContainsString('<script', $html);
        $this->assertStringNotContainsString('javascript:', $html);
        $this->assertStringNotContainsString('http://example.com', $html);
        $this->assertStringNotContainsString('<img', $html);
        $this->assertStringContainsString('href="https://example.com/a" rel="nofollow ugc noopener"', $html);
        $this->assertStringContainsString('<pre><code class="language-js">', $html);
        $this->assertNull(Markdown::safeUrl('http://example.com'));
        $this->assertNull(Markdown::safeUrl('https://user:pw@example.com'));
        $this->assertSame('https://example.com/x', Markdown::safeUrl('https://example.com/x'));
    }
}
