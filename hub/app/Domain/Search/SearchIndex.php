<?php

namespace App\Domain\Search;

use Illuminate\Database\Query\Builder;

/** Text matching strategy behind one interface: MySQL ngram FULLTEXT, PostgreSQL pg_trgm, or portable n-gram table. */
interface SearchIndex
{
    public function name(): string;

    /** Called after a document row is written; strategies with their own table fill it here. */
    public function index(int $docId, string $body): void;

    public function remove(int $docId): void;

    /**
     * Matching documents for an already normalised query. `$base` is a query on search_docs joined with visible
     * videos and already carrying the facet filters.
     *
     * @return array<int, float> doc id => text relevance in 0..1, best first
     */
    public function match(string $query, Builder $base, int $limit): array;
}
