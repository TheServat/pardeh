<?php

namespace App\Domain\Search;

use Illuminate\Database\Query\Builder;

/** MySQL 8 FULLTEXT WITH PARSER ngram (ngram_token_size=2). The index lives on search_docs.body itself. */
final class MysqlNgramIndex implements SearchIndex
{
    public function name(): string
    {
        return 'fulltext';
    }

    public function index(int $docId, string $body): void {}

    public function remove(int $docId): void {}

    public function match(string $query, Builder $base, int $limit): array
    {
        $rows = $base->whereRaw('MATCH(search_docs.body) AGAINST (? IN NATURAL LANGUAGE MODE)', [$query])
            ->selectRaw('search_docs.id as doc_id, MATCH(search_docs.body) AGAINST (? IN NATURAL LANGUAGE MODE) as rel', [$query])
            ->orderByDesc('rel')->limit($limit)->get();
        $max = (float) ($rows->max('rel') ?: 1);

        return $rows->mapWithKeys(fn ($r) => [(int) $r->doc_id => min(1.0, $r->rel / $max)])->all();
    }
}
