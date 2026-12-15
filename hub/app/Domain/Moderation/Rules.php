<?php

namespace App\Domain\Moderation;

use App\Domain\Site\Audit;
use App\Domain\Site\Settings;
use App\Models\User;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use InvalidArgumentException;

/**
 * The editable rules: term lists (versioned) and the thresholds. Every change bumps the rules version, which is part of
 * each scan's signature, and writes an audit entry with the before and after state.
 */
final class Rules
{
    public const CATEGORIES = ['adult', 'political', 'irrelevant'];

    /** All flag categories (the term lists cover the first three; the moderation API adds abuse). */
    public const FLAG_CATEGORIES = ['adult', 'political', 'irrelevant', 'abuse'];

    private static ?TermMatcher $matcher = null;

    private static int $matcherVersion = -1;

    public static function version(): int
    {
        return (int) Settings::get('moderation.rules_version', 1);
    }

    public static function autoHideEnabled(): bool
    {
        return (bool) Settings::get('moderation.autohide.enabled', false);
    }

    public static function autoHideThreshold(): float
    {
        return max(0.5, min(1.0, (float) Settings::get('moderation.autohide.threshold', 0.9)));
    }

    public static function layerEnabled(string $layer): bool
    {
        return (bool) Settings::get('moderation.layer.'.$layer, true);   // a layer also needs its keys in .env
    }

    public static function matcher(): TermMatcher
    {
        $version = self::version();
        if (self::$matcher === null || self::$matcherVersion !== $version) {
            $rows = Cache::remember('moderation:terms:'.$version, 3600, fn () => DB::table('moderation_terms')->where('enabled', true)->get(['category', 'term', 'weight'])->all());
            self::$matcher = new TermMatcher($rows);
            self::$matcherVersion = $version;
        }

        return self::$matcher;
    }

    /** Forgets the in-process matcher (tests, and workers after a long idle). */
    public static function flush(): void
    {
        self::$matcher = null;
        self::$matcherVersion = -1;
    }

    /** @param  array<string, mixed>  $values */
    public static function saveSettings(array $values, User $by): void
    {
        $autohide = (bool) ($values['autohide_enabled'] ?? false);
        $threshold = round(max(0.5, min(1.0, (float) ($values['autohide_threshold'] ?? 0.9))), 2);
        foreach (['moderation.autohide.enabled' => $autohide, 'moderation.autohide.threshold' => $threshold,
            'moderation.layer.openai' => (bool) ($values['layer_openai'] ?? false), 'moderation.layer.llm' => (bool) ($values['layer_llm'] ?? false), 'moderation.layer.youtube' => (bool) ($values['layer_youtube'] ?? false)] as $key => $value) {
            Settings::set($key, $value, $by);
        }
        self::bump($by);
    }

    /** Adds or updates a term. Returns false when nothing changed. */
    public static function saveTerm(User $by, string $category, string $lang, string $term, int $weight, bool $enabled = true, ?int $id = null): bool
    {
        $term = trim((string) preg_replace('/\s+/u', ' ', $term));
        if (! in_array($category, self::CATEGORIES, true) || ! in_array($lang, ['fa', 'en', 'any'], true) || mb_strlen($term) < 2 || mb_strlen($term) > 120 || $weight < 1 || $weight > 3
            || TextNormalizer::tokens(TextNormalizer::fold($term)) === []) {
            throw new InvalidArgumentException('Invalid term');
        }

        return DB::transaction(function () use ($by, $category, $lang, $term, $weight, $enabled, $id): bool {
            $before = $id !== null ? DB::table('moderation_terms')->where('id', $id)->lockForUpdate()->first() : DB::table('moderation_terms')->where(['category' => $category, 'term' => $term])->lockForUpdate()->first();
            $row = ['category' => $category, 'lang' => $lang, 'term' => $term, 'weight' => $weight, 'enabled' => $enabled, 'updated_at' => now()];
            if ($before === null) {
                DB::table('moderation_terms')->insert($row + ['created_by' => $by->id, 'created_at' => now()]);
                Audit::log($by, 'moderation.term.add', 'term', $term, null, ['category' => $category, 'weight' => $weight]);
            } else {
                $same = $before->category === $category && $before->lang === $lang && $before->term === $term && (int) $before->weight === $weight && (bool) $before->enabled === $enabled;
                if ($same) {
                    return false;
                }
                DB::table('moderation_terms')->where('id', $before->id)->update($row);
                Audit::log($by, 'moderation.term.update', 'term', $before->id, ['category' => $before->category, 'term' => $before->term, 'weight' => $before->weight, 'enabled' => (bool) $before->enabled], ['category' => $category, 'term' => $term, 'weight' => $weight, 'enabled' => $enabled]);
            }
            self::bump($by);

            return true;
        });
    }

    public static function deleteTerm(User $by, int $id): void
    {
        DB::transaction(function () use ($by, $id): void {
            $row = DB::table('moderation_terms')->where('id', $id)->lockForUpdate()->first();
            if ($row === null) {
                return;
            }
            DB::table('moderation_terms')->where('id', $id)->delete();
            Audit::log($by, 'moderation.term.delete', 'term', $id, ['category' => $row->category, 'term' => $row->term, 'weight' => $row->weight], null);
            self::bump($by);
        });
    }

    /** Adds many terms, one per line ("term" or "term|weight"). Returns how many were added or changed. */
    public static function importLines(User $by, string $category, string $lang, string $text): int
    {
        $n = 0;
        foreach (preg_split('/\R/u', $text) ?: [] as $line) {
            [$term, $weight] = array_pad(explode('|', trim($line), 2), 2, '2');
            if (trim($term) === '') {
                continue;
            }
            try {
                $n += self::saveTerm($by, $category, $lang, $term, (int) trim($weight), true) ? 1 : 0;
            } catch (InvalidArgumentException) {
                continue;
            }
        }

        return $n;
    }

    /** Atomic: the row is created first, then locked, so two concurrent edits always produce two different versions. */
    private static function bump(User $by): void
    {
        DB::transaction(function () use ($by): void {
            DB::table('site_settings')->insertOrIgnore(['key' => 'moderation.rules_version', 'value' => json_encode(1), 'updated_by' => $by->id, 'updated_at' => now()]);
            $cur = (int) json_decode((string) DB::table('site_settings')->where('key', 'moderation.rules_version')->lockForUpdate()->value('value'), true);
            DB::table('site_settings')->where('key', 'moderation.rules_version')->update(['value' => json_encode($cur + 1), 'updated_by' => $by->id, 'updated_at' => now()]);
            Audit::log($by, 'moderation.rules_version', 'setting', 'moderation.rules_version', ['value' => $cur], ['value' => $cur + 1]);
        });
        Settings::bump();
        self::flush();
    }
}
