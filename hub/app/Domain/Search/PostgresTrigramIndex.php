<?php

namespace App\Domain\Search;

use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/** PostgreSQL pg_trgm: a GIN trigram index on search_docs.body; word_similarity ranks fuzzy matches. */
final class PostgresTrigramIndex implements SearchIndex
{
    public function name(): string
    {
        return 'trgm';
    }

    public function index(int $docId, string $body): void {}

    public function remove(int $docId): void {}

    public function match(string $query, Builder $base, int $limit): array
    {
        DB::statement("select set_config('pg_trgm.word_similarity_threshold', '0.45', false)");
        $rows = $base->whereRaw('? <% search_docs.body', [$query])
            ->selectRaw('search_docs.id as doc_id, word_similarity(?, search_docs.body) as rel', [$query])
            ->orderByDesc('rel')->limit($limit)->get();

        return $rows->mapWithKeys(fn ($r) => [(int) $r->doc_id => min(1.0, (float) $r->rel)])->all();
    }
}
