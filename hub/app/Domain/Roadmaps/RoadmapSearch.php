<?php

namespace App\Domain\Roadmaps;

use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Search over published roadmaps in Persian and English.
 *
 * Candidates come from PostgreSQL full-text search (weighted tsvector: title > tags > summary > description, step titles
 * ranked apart) OR pg_trgm similarity (typos, partial words). On other engines a small PHP scorer reads the same documents.
 * The final score blends relevance, query coverage, featured, level match, popularity and an official bonus.
 *
 * Seam for embeddings: {@see self::semanticScores()} may return roadmap_id => 0..1 and is blended in; it returns [] today.
 */
final class RoadmapSearch
{
    public function __construct(private readonly RoadmapCatalog $catalog) {}

    /**
     * @param  array{level?: ?string, origin?: string, category?: ?int, offset?: int, limit?: int}  $o
     * @return array{ids: list<int>, total: int, suggestion: ?string, query: string}
     */
    public function search(string $raw, array $o = []): array
    {
        $q = Text::query(mb_substr($raw, 0, 120));
        $empty = ['ids' => [], 'total' => 0, 'suggestion' => null, 'query' => $q];
        if ($q === '') {
            return $empty;
        }
        $variants = Synonyms::variants($q);
        $base = $this->catalog->applyVisible(DB::table('roadmap_search as s')->join('roadmaps as r', 'r.id', '=', 's.roadmap_id'));
        $this->catalog->filters($base, $o);
        $limit = (int) config('roadmaps.search.candidates');
        $rows = DB::getDriverName() === 'pgsql' ? $this->pgCandidates($base, $q, $variants, $limit) : $this->phpCandidates($base, $q, $variants, $limit);
        $semantic = $this->semanticScores($q, array_keys($rows));

        $w = config('roadmaps.weights');
        $level = in_array($o['level'] ?? null, config('roadmaps.levels'), true) ? $o['level'] : $this->levelIn($q);
        $scored = [];
        foreach ($rows as $id => $c) {
            $coverage = $this->coverage($variants, $c['text']);
            $rel = 0.40 * min(1.0, $c['r1'] * 1.6) + 0.05 * min(1.0, $c['r2'] * 2) + 0.25 * min(1.0, $c['sim']) + 0.10 * min(1.0, $c['tsim']) + 0.20 * $coverage + 0.10 * ($semantic[$id] ?? 0.0);
            $score = $rel + ($c['featured'] ? $w['featured'] : 0) + ($level !== null && $c['level'] === $level ? $w['level'] : 0)
                + $w['popularity'] * min(1.0, log(1 + $c['learners']) / log(1001)) + ($c['origin'] === 'official' ? $w['official'] : 0);
            // Drop weak accidental trigram hits unless they are genuinely close.
            if ($c['r1'] <= 0 && $c['r2'] <= 0 && $coverage <= 0 && $c['sim'] < 0.45) {
                continue;
            }
            $scored[$id] = $score;
        }
        arsort($scored);
        $ids = array_keys($scored);
        $total = count($ids);
        $page = array_slice($ids, max(0, (int) ($o['offset'] ?? 0)), min(50, max(1, (int) ($o['limit'] ?? config('roadmaps.page_size')))));

        return ['ids' => array_map('intval', $page), 'total' => $total, 'suggestion' => $total < 3 ? $this->didYouMean($q) : null, 'query' => $q];
    }

    /** Short list for the search box: titles and categories. Cached per normalised query. @return array{roadmaps: list<array<string, mixed>>, categories: list<array<string, mixed>>} */
    public function suggest(string $raw, string $lang): array
    {
        $q = Text::query(mb_substr($raw, 0, 60));
        if (mb_strlen($q) < 2) {
            return ['roadmaps' => [], 'categories' => []];
        }

        return Cache::remember('roadmaps:suggest:'.$lang.':'.md5($q), (int) config('roadmaps.search.suggest_ttl'), function () use ($q, $lang): array {
            $res = $this->search($q, ['limit' => 6]);
            $cards = array_map(fn ($c) => ['slug' => $c['slug'], 'title' => $c['title'], 'origin' => $c['origin'], 'level' => $c['level'], 'category' => $c['category']['name'] ?? null], $this->catalog->cards($res['ids'], $lang));
            $cats = [];
            foreach ($this->flatCategories($lang) as $c) {
                if (str_contains(Text::query($c['name_fa'].' '.$c['name_en']), $q) && count($cats) < 3) {
                    $cats[] = ['slug' => $c['slug'], 'name' => $c['name'], 'count' => $c['count']];
                }
            }

            return ['roadmaps' => $cards, 'categories' => $cats, 'suggestion' => $res['suggestion']];
        });
    }

    /**
     * Related roadmaps: shared tags, same or sibling category and similar titles.
     *
     * @return list<int>
     */
    public function similar(int $roadmapId, int $limit = 6): array
    {
        $self = DB::table('roadmaps')->where('id', $roadmapId)->first();
        $doc = DB::table('roadmap_search')->where('roadmap_id', $roadmapId)->first();
        if ($self === null) {
            return [];
        }
        $tags = DB::table('roadmap_tags')->where('roadmap_id', $roadmapId)->pluck('tag')->all();
        $parent = $self->category_id === null ? null : DB::table('roadmap_categories')->where('id', $self->category_id)->value('parent_id');
        $cats = $self->category_id === null ? [] : [(int) $self->category_id];
        if ($parent !== null) {
            $cats = array_merge($cats, $this->catalog->subtree((int) $parent));
        }
        $pool = $this->catalog->applyVisible(DB::table('roadmaps as r'))->where('r.id', '<>', $roadmapId)->leftJoin('roadmap_search as s', 's.roadmap_id', '=', 'r.id')
            ->where(function (Builder $w) use ($tags, $cats, $doc): void {
                $w->whereIn('r.id', DB::table('roadmap_tags')->whereIn('tag', $tags ?: [''])->select('roadmap_id'));
                if ($cats !== []) {
                    $w->orWhereIn('r.category_id', $cats);
                }
                if ($doc !== null && DB::getDriverName() === 'pgsql') {
                    $w->orWhereRaw('similarity(s.t_title, ?) > 0.25', [mb_substr($doc->t_title, 0, 200)]);
                }
            })->limit(120)->get(['r.id', 'r.category_id', 'r.featured', 'r.origin', 'r.learners_count', 's.t_title', 's.t_fuzzy']);
        $theirTags = DB::table('roadmap_tags')->whereIn('roadmap_id', $pool->pluck('id'))->get()->groupBy('roadmap_id');
        $scored = [];
        foreach ($pool as $c) {
            $shared = count(array_intersect($tags, $theirTags->get($c->id)?->pluck('tag')->all() ?? []));
            $sameCat = $self->category_id !== null && (int) $c->category_id === (int) $self->category_id;
            $sim = $doc === null ? 0.0 : Text::similarity((string) $doc->t_title, (string) $c->t_title);
            $scored[(int) $c->id] = 0.45 * min(1.0, $shared / 3) + 0.2 * ($sameCat ? 1 : 0) + 0.05 * ($sameCat || $c->category_id === null ? 0 : 1) + 0.3 * $sim
                + ($c->featured ? 0.02 : 0) + ($c->origin === 'official' ? 0.03 : 0) + 0.05 * min(1.0, log(1 + $c->learners_count) / log(1001));
        }
        arsort($scored);

        return array_slice(array_keys($scored), 0, $limit);
    }

    /** Embedding seam: roadmap_id => 0..1. Not implemented on purpose (server limits); blended with a small weight when present. @param  list<int>  $ids @return array<int, float> */
    protected function semanticScores(string $query, array $ids): array
    {
        return [];
    }

    // ---- engines ---------------------------------------------------------------------------------------------

    /**
     * @param  list<string>  $variants
     * @return array<int, array<string, mixed>>
     */
    private function pgCandidates(Builder $base, string $q, array $variants, int $limit): array
    {
        $ts = $this->tsQuery($variants);
        DB::statement("select set_config('pg_trgm.word_similarity_threshold', '0.45', false)");
        $sel = 's.roadmap_id as id, s.t_title, s.t_tags, s.t_summary, s.t_fuzzy, r.featured, r.level, r.origin, r.learners_count, word_similarity(?, s.t_fuzzy) as sim, word_similarity(?, s.t_title) as tsim';   // tsim: a typo that hits the title beats one that only hits the description
        $bind = [$q, $q];
        if ($ts !== null) {
            $sel .= ", ts_rank_cd('{0.1,0.2,0.5,1.0}', s.tsv, to_tsquery('simple', ?), 32) as r1, ts_rank_cd(s.tsv_steps, to_tsquery('simple', ?), 32) as r2";
            array_push($bind, $ts, $ts);
        } else {
            $sel .= ', 0 as r1, 0 as r2';
        }
        $base->selectRaw($sel, $bind)->where(function (Builder $w) use ($ts, $q): void {
            if ($ts !== null) {
                $w->whereRaw("s.tsv @@ to_tsquery('simple', ?)", [$ts])->orWhereRaw("s.tsv_steps @@ to_tsquery('simple', ?)", [$ts]);
            }
            $w->orWhereRaw('? <% s.t_fuzzy', [$q]);
        });
        $out = [];
        foreach ($base->orderByRaw('sim desc')->limit($limit)->get() as $r) {
            $out[(int) $r->id] = $this->candidate($r, (float) $r->r1, (float) $r->r2, (float) $r->sim, (float) $r->tsim);
        }

        return $out;
    }

    /**
     * PHP scorer for engines without tsvector/pg_trgm (development on SQLite/MySQL).
     *
     * @param  list<string>  $variants
     * @return array<int, array<string, mixed>>
     */
    private function phpCandidates(Builder $base, string $q, array $variants, int $limit): array
    {
        $out = [];
        $rows = $base->limit(2000)->get(['s.roadmap_id as id', 's.t_title', 's.t_tags', 's.t_summary', 's.t_desc', 's.t_steps', 's.t_fuzzy', 'r.featured', 'r.level', 'r.origin', 'r.learners_count']);
        foreach ($rows as $r) {
            $best = 0.0;
            $r2 = 0.0;
            foreach ($variants as $v) {
                $words = explode(' ', $v);
                $sum = 0.0;
                $sum2 = 0.0;
                foreach ($words as $i => $word) {
                    $last = $i === count($words) - 1;
                    $sum += max($this->has($r->t_title, $word, $last) * 1.0, $this->has($r->t_tags, $word, $last) * 0.5, $this->has($r->t_summary, $word, $last) * 0.25, $this->has($r->t_desc, $word, $last) * 0.1);
                    $sum2 += $this->has($r->t_steps, $word, $last);
                }
                $best = max($best, $sum / count($words));
                $r2 = max($r2, $sum2 / count($words));
            }
            $sim = 0.0;
            foreach (explode(' ', $q) as $word) {
                $m = 0.0;
                foreach (array_slice(array_unique(explode(' ', (string) $r->t_fuzzy)), 0, 400) as $tok) {
                    $m = max($m, Text::similarity($word, $tok));
                }
                $sim += $m;
            }
            $sim /= max(1, count(explode(' ', $q)));
            if ($best > 0 || $r2 > 0 || $sim >= 0.45) {
                $out[(int) $r->id] = $this->candidate($r, $best, $r2, $sim);
            }
        }
        uasort($out, fn ($a, $b) => $b['r1'] + $b['sim'] <=> $a['r1'] + $a['sim']);

        return array_slice($out, 0, $limit, true);
    }

    private function has(string $text, string $word, bool $prefix): int
    {
        $padded = ' '.$text.' ';

        return str_contains($padded, ' '.$word.' ') || ($prefix && str_contains($padded, ' '.$word)) ? 1 : 0;
    }

    /** @return array<string, mixed> */
    private function candidate(object $r, float $r1, float $r2, float $sim, float $tsim = 0.0): array
    {
        return ['r1' => $r1, 'r2' => $r2, 'sim' => $sim, 'tsim' => $tsim, 'featured' => (bool) $r->featured, 'level' => $r->level, 'origin' => $r->origin, 'learners' => (int) $r->learners_count,
            'text' => trim(($r->t_title ?? '').' '.($r->t_tags ?? '').' '.($r->t_summary ?? ''))];
    }

    /** Share of query words (best variant) found as whole words or prefixes in title, tags and summary. @param  list<string>  $variants */
    private function coverage(array $variants, string $text): float
    {
        $best = 0.0;
        foreach ($variants as $v) {
            $words = explode(' ', $v);
            $hit = 0;
            foreach ($words as $i => $w) {
                $hit += $this->has($text, $w, $i === count($words) - 1);
            }
            $best = max($best, $hit / count($words));
        }

        return $best;
    }

    /**
     * to_tsquery text: variants OR-ed, words inside a variant AND-ed, last word as a prefix. Words contain only letters and digits.
     *
     * @param  list<string>  $variants
     */
    private function tsQuery(array $variants): ?string
    {
        $parts = [];
        foreach ($variants as $v) {
            $terms = [];
            $words = array_values(array_filter(explode(' ', $v), fn ($w) => preg_match('/^[\p{L}\p{N}]+$/u', $w) === 1));
            foreach ($words as $i => $w) {
                $terms[] = "'".$w."'".($i === count($words) - 1 ? ':*' : '');
            }
            if ($terms !== []) {
                $parts[] = '('.implode(' & ', $terms).')';
            }
        }

        return $parts === [] ? null : implode(' | ', $parts);
    }

    private function levelIn(string $q): ?string
    {
        $map = ['beginner' => ['beginner', 'مبتدی', 'پایه'], 'intermediate' => ['intermediate', 'متوسط'], 'advanced' => ['advanced', 'پیشرفته']];
        foreach ($map as $level => $words) {
            foreach ($words as $w) {
                if (str_contains(' '.$q.' ', ' '.Text::query($w).' ')) {
                    return $level;
                }
            }
        }

        return null;
    }

    /** @return list<array<string, mixed>> */
    private function flatCategories(string $lang): array
    {
        $out = [];
        $walk = function (array $nodes) use (&$walk, &$out): void {
            foreach ($nodes as $n) {
                $out[] = $n;
                $walk($n['children']);
            }
        };
        $walk($this->catalog->tree($lang));

        return $out;
    }

    // ---- did you mean ----------------------------------------------------------------------------------------

    /** @return array<string, int> vocabulary token => frequency over the published roadmaps */
    private function vocabulary(): array
    {
        return Cache::remember('roadmaps:vocab', (int) config('roadmaps.search.vocab_ttl'), function (): array {
            $vocab = [];
            foreach ($this->catalog->applyVisible(DB::table('roadmaps as r'))->join('roadmap_search as s', 's.roadmap_id', '=', 'r.id')->limit(3000)->get(['s.t_title', 's.t_tags', 's.t_fuzzy']) as $r) {
                foreach (explode(' ', $r->t_title.' '.$r->t_tags.' '.$r->t_fuzzy) as $t) {
                    if (mb_strlen($t) >= 3) {
                        $vocab[$t] = ($vocab[$t] ?? 0) + 1;
                    }
                }
            }

            return $vocab;
        });
    }

    private function didYouMean(string $q): ?string
    {
        $vocab = $this->vocabulary();
        $out = [];
        $changed = false;
        foreach (explode(' ', $q) as $w) {
            if (isset($vocab[$w]) || mb_strlen($w) < 3) {
                $out[] = $w;

                continue;
            }
            $best = null;
            $bestScore = 0.0;
            foreach ($vocab as $tok => $freq) {
                if (isset($vocab[$w]) || abs(mb_strlen($tok) - mb_strlen($w)) > 3) {
                    continue;
                }
                $s = Text::similarity($w, (string) $tok) + 0.01 * min(10, $freq);
                if ($s > $bestScore) {
                    [$best, $bestScore] = [(string) $tok, $s];
                }
            }
            if ($best !== null && $bestScore >= 0.5) {
                $out[] = $best;
                $changed = true;
            } else {
                $out[] = $w;
            }
        }

        return $changed ? implode(' ', $out) : null;
    }
}
