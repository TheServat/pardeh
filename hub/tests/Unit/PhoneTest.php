<?php

namespace Tests\Unit;

use App\Domain\Messenger\Phone;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

class PhoneTest extends TestCase
{
    /** @return array<string, array{?string, ?string}> */
    public static function cases(): array
    {
        return [
            'local' => ['09121234567', '+989121234567'],
            'international no plus' => ['989121234567', '+989121234567'],
            'plus' => ['+989121234567', '+989121234567'],
            'double zero' => ['00989121234567', '+989121234567'],
            'spaces and dashes' => ['+98 912-123 45 67', '+989121234567'],
            'brackets' => ['(0912) 123.4567', '+989121234567'],
            'persian digits' => ['۰۹۱۲۱۲۳۴۵۶۷', '+989121234567'],
            'arabic digits' => ['٠٩١٢١٢٣٤٥٦٧', '+989121234567'],
            'persian digits international' => ['+۹۸۹۱۲۱۲۳۴۵۶۷', '+989121234567'],
            'trunk zero kept' => ['+9809121234567', '+989121234567'],
            'telegram style foreign' => ['971577777777', '+971577777777'],
            'other country with plus' => ['+14155552671', '+14155552671'],
            'bare ten digits' => ['9121234567', '+989121234567'],
            'hyphens' => ['+98-912-123-4567', '+989121234567'],
            'spaced' => ['+98 912 123 4567', '+989121234567'],
            'lrm rlm zwnj' => ["\u{200e}+98\u{200f} 912\u{200c}1234567", '+989121234567'],
            'nbsp and narrow nbsp' => ["0912\u{00a0}123\u{202f}4567", '+989121234567'],
            'bom and zwj' => ["\u{feff}09121234567\u{200d}", '+989121234567'],
            'arabic indic local' => ['٠٩١٢١٢٣٤٥٦٧', '+989121234567'],
            'mixed digit scripts' => ['۰۹١٢1234567', '+989121234567'],
            'plus with spaces other' => ['+971 57 777 7777', '+971577777777'],
            'iran landline shape rejected' => ['+98211234567', null],
            'too short' => ['0912123', null],
            'too long iran' => ['98912123456789', null],
            'letters' => ['09121abc567', null],
            'empty' => ['', null],
            'null' => [null, null],
            'leading zero foreign' => ['0123456789', null],
        ];
    }

    #[DataProvider('cases')]
    public function test_normalise(?string $in, ?string $out): void
    {
        $this->assertSame($out, Phone::normalise($in));
    }

    public function test_mask_never_shows_the_full_number(): void
    {
        $this->assertSame('+98912***4567', Phone::mask('+989121234567'));
    }
}
