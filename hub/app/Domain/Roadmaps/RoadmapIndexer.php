<?php

namespace App\Domain\Roadmaps;

use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/** Rebuilds the search document and tag rows of a roadmap. Call inside the transaction that changed it. */
final class RoadmapIndexer
{
    public function reindex(int $roadmapId): void
    {
        $r = DB::table('roadmaps')->where('id', $roadmapId)->first();
        if ($r === null) {
            DB::table('roadmap_search')->where('roadmap_id', $roadmapId)->delete();

            return;
        }
        $cat = $r->category_id === null ? null : DB::table('roadmap_categories')->where('id', $r->category_id)->first();
        $tags = array_values(array_filter(array_map('strval', json_decode((string) $r->tags, true) ?: [])));
        $stepTitles = DB::table('roadmap_steps')->where('roadmap_id', $roadmapId)->get(['title_fa', 'title_en', 'yt_title'])
            ->flatMap(fn ($s) => [$s->title_fa, $s->title_en, $s->yt_title])->merge(
                DB::table('roadmap_sections')->where('roadmap_id', $roadmapId)->get(['title_fa', 'title_en'])->flatMap(fn ($s) => [$s->title_fa, $s->title_en]))
            ->filter()->implode("\n");
        $title = $r->title_fa."\n".$r->title_en;
        $tagText = implode("\n", $tags)."\n".($cat === null ? '' : $cat->name_fa."\n".$cat->name_en);
        $row = [
            't_title' => Text::index($title), 't_tags' => Text::index($tagText), 't_summary' => Text::index($r->summary_fa."\n".$r->summary_en),
            't_desc' => Text::index(mb_substr($r->description_fa."\n".$r->description_en, 0, 20000)), 't_steps' => Text::index($stepTitles),
        ];
        $row['t_fuzzy'] = trim($row['t_title'].' '.$row['t_tags'].' '.Text::index($stepTitles));
        DB::table('roadmap_search')->updateOrInsert(['roadmap_id' => $roadmapId], $row);

        DB::table('roadmap_tags')->where('roadmap_id', $roadmapId)->delete();
        $norm = array_values(array_unique(array_filter(array_map(fn ($t) => mb_substr(Text::query($t), 0, 80), $tags))));
        DB::table('roadmap_tags')->insert(array_map(fn ($t) => ['roadmap_id' => $roadmapId, 'tag' => $t], $norm));
        Cache::forget('roadmaps:vocab');
    }

    public function reindexCategory(int $categoryId): void
    {
        foreach (DB::table('roadmaps')->where('category_id', $categoryId)->pluck('id') as $id) {
            $this->reindex((int) $id);
        }
    }
}
