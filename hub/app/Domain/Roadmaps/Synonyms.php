<?php

namespace App\Domain\Roadmaps;

use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Synonym groups (fa<->en and within a language). A built-in set of common technical terms plus the groups the admin
 * edits in the panel. A query that contains any phrase of a group is also searched with each of the group's other phrases.
 */
final class Synonyms
{
    private const BUILTIN = [
        ['javascript', 'js', 'جاوااسکریپت', 'جاوا اسکریپت'], ['typescript', 'ts', 'تایپ اسکریپت'], ['python', 'پایتون'],
        ['machine learning', 'ml', 'یادگیری ماشین', 'یادگیری ماشینی'], ['deep learning', 'یادگیری عمیق'], ['artificial intelligence', 'ai', 'هوش مصنوعی'],
        ['data science', 'علم داده', 'داده کاوی'], ['programming', 'coding', 'برنامه نویسی', 'کدنویسی'], ['database', 'پایگاه داده', 'دیتابیس'],
        ['algorithm', 'الگوریتم'], ['web development', 'توسعه وب', 'برنامه نویسی وب'], ['frontend', 'front end', 'فرانت اند'], ['backend', 'back end', 'بک اند'],
        ['design', 'طراحی'], ['ui ux', 'ux', 'ui', 'تجربه کاربری'], ['mathematics', 'math', 'ریاضی', 'ریاضیات'], ['physics', 'فیزیک'], ['music', 'موسیقی'],
        ['business', 'کسب و کار', 'بیزینس'], ['marketing', 'بازاریابی', 'مارکتینگ'], ['grammar', 'گرامر', 'دستور زبان'], ['english', 'انگلیسی', 'زبان انگلیسی'],
    ];

    private const KEY = 'roadmaps:synonyms';

    /** @return list<list<string>> normalised, each group has at least two distinct phrases */
    public static function groups(): array
    {
        return Cache::remember(self::KEY, 600, function (): array {
            $raw = self::BUILTIN;
            foreach (DB::table('roadmap_synonyms')->where('enabled', true)->pluck('terms') as $terms) {
                $raw[] = preg_split('/[,\n،;]+/u', (string) $terms) ?: [];
            }
            $groups = [];
            foreach ($raw as $g) {
                $g = array_values(array_unique(array_filter(array_map(fn ($t) => Text::query((string) $t), $g), fn ($t) => $t !== '')));
                if (count($g) >= 2) {
                    $groups[] = $g;
                }
            }

            return $groups;
        });
    }

    public static function flush(): void
    {
        Cache::forget(self::KEY);
    }

    /**
     * The query itself first, then the query with one matching phrase swapped for each synonym ("python course" -> "پایتون course").
     *
     * @return list<string>
     */
    public static function variants(string $normalizedQuery, int $max = 12): array
    {
        $out = [$normalizedQuery];
        $padded = ' '.$normalizedQuery.' ';
        foreach (self::groups() as $group) {
            foreach ($group as $phrase) {
                if (! str_contains($padded, ' '.$phrase.' ')) {
                    continue;
                }
                foreach ($group as $other) {
                    if ($other !== $phrase) {
                        $out[] = trim(str_replace(' '.$phrase.' ', ' '.$other.' ', $padded));
                    }
                }
            }
        }

        return array_slice(array_values(array_unique($out)), 0, $max);
    }
}
