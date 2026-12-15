<?php

namespace App\Domain\Search;

use Illuminate\Support\Facades\DB;

final class SearchIndexFactory
{
    public static function make(): SearchIndex
    {
        $strategy = config('hub.search.strategy');
        if ($strategy === 'auto') {
            $strategy = self::detect();
        }

        return match ($strategy) {
            'trgm' => new PostgresTrigramIndex,
            'fulltext' => new MysqlNgramIndex,
            default => new GramIndex,
        };
    }

    /** Engine detection from the server version string: MariaDB has no ngram parser, so it uses the gram table. */
    public static function detect(): string
    {
        $driver = DB::getDriverName();
        if ($driver === 'pgsql') {
            return 'trgm';
        }
        if ($driver === 'mysql') {
            $version = strtolower((string) DB::selectOne('select version() as v')->v);

            return str_contains($version, 'mariadb') ? 'grams' : 'fulltext';
        }

        return 'grams';
    }
}
