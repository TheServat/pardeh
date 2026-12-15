<?php

namespace App\Domain\Search;

use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/**
 * Portable fuzzy index: distinct character 3-grams of the normalised text in a narrow (gram, doc_id) table. A query is
 * scored by the share of its grams a document contains, which tolerates typos and works for Persian without a parser.
 */
final class GramIndex implements SearchIndex
{
    public function name(): string
    {
        return 'grams';
    }

    public function index(int $docId, string $body): void
    {
        DB::table('search_grams')->where('doc_id', $docId)->delete();
        $rows = array_map(fn (int $g) => ['gram' => $g, 'doc_id' => $docId], self::grams($body));
        foreach (array_chunk($rows, 500) as $chunk) {
            DB::table('search_grams')->insertOrIgnore($chunk);
        }
    }

    public function remove(int $docId): void
    {
        DB::table('search_grams')->where('doc_id', $docId)->delete();
    }

    public function match(string $query, Builder $base, int $limit): array
    {
        $grams = self::grams($query);
        if ($grams === []) {
            // Queries shorter than 3 characters have no gram: fall back to a substring scan of the (filtered) docs.
            $ids = $base->where('search_docs.body', 'like', '%'.addcslashes($query, '%_\\').'%')->limit($limit)->pluck('search_docs.id');

            return $ids->mapWithKeys(fn ($id) => [(int) $id => 0.5])->all();
        }
        $rows = $base->join('search_grams', 'search_grams.doc_id', '=', 'search_docs.id')
            ->whereIn('search_grams.gram', $grams)
            ->groupBy('search_docs.id')
            ->selectRaw('search_docs.id as doc_id, count(*) as hits')
            ->orderByDesc('hits')->orderBy('search_docs.id')->limit($limit)->get();
        $total = count($grams);
        $out = [];
        foreach ($rows as $r) {
            $out[(int) $r->doc_id] = min(1.0, $r->hits / $total);
        }

        return $out;
    }

    /** @return list<int> distinct 31-bit gram hashes */
    public static function grams(string $text): array
    {
        $out = [];
        foreach (explode("\n", $text) as $line) {
            $line = ' '.trim($line).' ';
            $n = mb_strlen($line);
            for ($i = 0; $i + 3 <= $n; $i++) {
                $gram = mb_substr($line, $i, 3);
                if (trim($gram) !== '') {
                    $out[crc32($gram) & 0x7FFFFFFF] = true;
                }
            }
        }

        return array_keys($out);
    }
}
