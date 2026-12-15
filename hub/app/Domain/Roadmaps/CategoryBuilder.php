<?php

namespace App\Domain\Roadmaps;

use App\Domain\Site\Audit;
use App\Models\User;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

/** Admin-only writes to the category tree. Edits of one category use its version; moving/ordering uses a token of the whole tree. */
final class CategoryBuilder
{
    public function __construct(private readonly RoadmapIndexer $indexer) {}

    /** @param  array<string, mixed>  $d */
    public function create(User $actor, array $d): int
    {
        RoadmapAccess::assertAdmin($actor);
        $parent = ($d['parent_id'] ?? null) ?: null;
        if ($parent !== null && ! DB::table('roadmap_categories')->where('id', $parent)->exists()) {
            throw new RoadmapInvalid('bad_category');
        }
        $id = (int) DB::table('roadmap_categories')->insertGetId($this->fields($d) + [
            'parent_id' => $parent, 'slug' => $this->slug((string) (($d['name_en'] ?? '') ?: ($d['name_fa'] ?? ''))), 'sort_order' => (int) DB::table('roadmap_categories')->where('parent_id', $parent)->max('sort_order') + 1,
            'version' => 1, 'created_at' => now(), 'updated_at' => now(),
        ]);
        Audit::log($actor, 'roadmap.category.create', 'roadmap_category', $id, null, ['name' => $d['name_en'] ?? $d['name_fa'] ?? '']);

        return $id;
    }

    /** @param  array<string, mixed>  $d */
    public function update(User $actor, int $id, int $version, array $d): void
    {
        RoadmapAccess::assertAdmin($actor);
        DB::transaction(function () use ($actor, $id, $version, $d): void {
            $row = DB::table('roadmap_categories')->where('id', $id)->lockForUpdate()->first() ?? throw new RoadmapInvalid('not_found');
            if ((int) $row->version !== $version) {
                throw new VersionConflict((int) $row->version);
            }
            DB::table('roadmap_categories')->where('id', $id)->update($this->fields($d) + ['version' => $version + 1, 'updated_at' => now()]);
            $this->indexer->reindexCategory($id);   // the category name is part of every member roadmap's search text
            Audit::log($actor, 'roadmap.category.update', 'roadmap_category', $id, (array) $row, $this->fields($d));
        });
    }

    public function delete(User $actor, int $id): void
    {
        RoadmapAccess::assertAdmin($actor);
        DB::transaction(function () use ($actor, $id): void {
            $row = DB::table('roadmap_categories')->where('id', $id)->lockForUpdate()->first() ?? throw new RoadmapInvalid('not_found');
            if (DB::table('roadmap_categories')->where('parent_id', $id)->exists()) {
                throw new RoadmapInvalid('category_has_children');
            }
            $members = DB::table('roadmaps')->where('category_id', $id)->pluck('id');
            DB::table('roadmap_categories')->where('id', $id)->delete();   // roadmaps keep existing, uncategorised (FK nullOnDelete)
            foreach ($members as $m) {
                $this->indexer->reindex((int) $m);
            }
            Audit::log($actor, 'roadmap.category.delete', 'roadmap_category', $id, (array) $row);
        });
    }

    /** Fingerprint of the tree shape; the editor sends the one it loaded. */
    public static function token(): string
    {
        return md5(DB::table('roadmap_categories')->orderBy('id')->get(['id', 'parent_id', 'sort_order'])->map(fn ($c) => "$c->id:$c->parent_id:$c->sort_order")->implode(','));
    }

    /**
     * Saves the whole tree shape. Cycles are rejected.
     *
     * @param  list<array{id: int, parent_id: ?int}>  $flat  categories in display order (siblings keep their relative order)
     */
    public function saveTree(User $actor, string $token, array $flat): void
    {
        RoadmapAccess::assertAdmin($actor);
        DB::transaction(function () use ($actor, $token, $flat): void {
            DB::table('roadmap_categories')->lockForUpdate()->pluck('id');   // serialise concurrent tree edits
            if (! hash_equals(self::token(), $token)) {
                throw new VersionConflict(0);
            }
            $existing = DB::table('roadmap_categories')->pluck('id')->map(fn ($i) => (int) $i)->all();
            $ids = array_map(fn ($c) => (int) $c['id'], $flat);
            sort($existing);
            $sorted = $ids;
            sort($sorted);
            if ($existing !== $sorted) {
                throw new RoadmapInvalid('order_mismatch');
            }
            $parents = [];
            foreach ($flat as $c) {
                $parents[(int) $c['id']] = ($c['parent_id'] ?? null) === null ? null : (int) $c['parent_id'];
            }
            foreach ($parents as $id => $p) {
                for ($hops = 0, $cur = $p; $cur !== null; $cur = $parents[$cur] ?? null) {
                    if ($cur === $id || ++$hops > 100 || ! array_key_exists($cur, $parents)) {
                        throw new RoadmapInvalid('category_cycle');
                    }
                }
            }
            $pos = [];
            foreach ($flat as $c) {
                $p = $parents[(int) $c['id']];
                $pos[$p ?? 0] = ($pos[$p ?? 0] ?? -1) + 1;
                DB::table('roadmap_categories')->where('id', (int) $c['id'])->update(['parent_id' => $p, 'sort_order' => $pos[$p ?? 0]]);
            }
            Audit::log($actor, 'roadmap.category.reorder', 'roadmap_category', '-', null, ['count' => count($flat)]);
        });
    }

    /**
     * @param  array<string, mixed>  $d
     * @return array<string, mixed>
     */
    private function fields(array $d): array
    {
        $fa = trim((string) ($d['name_fa'] ?? ''));
        $en = trim((string) ($d['name_en'] ?? ''));
        if ($fa === '' || $en === '') {
            throw new RoadmapInvalid('name_required');
        }

        return ['name_fa' => $fa, 'name_en' => $en, 'description_fa' => $d['description_fa'] ?? null, 'description_en' => $d['description_en'] ?? null,
            'icon' => ($d['icon'] ?? null) ? mb_substr((string) $d['icon'], 0, 40) : null, 'published' => (bool) ($d['published'] ?? false)];
    }

    private function slug(string $name): string
    {
        $base = Str::limit(Str::slug($name), 80, '') ?: 'category';
        $slug = $base;
        for ($i = 2; DB::table('roadmap_categories')->where('slug', $slug)->exists(); $i++) {
            $slug = $base.'-'.$i;
        }

        return $slug;
    }
}
