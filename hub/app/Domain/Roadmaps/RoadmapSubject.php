<?php

namespace App\Domain\Roadmaps;

use App\Social\Attachable;
use Illuminate\Support\Facades\DB;

/** Roadmaps as a subject of the social module (likes, saves, comments, notifications, reports). Visibility is the catalog's own rule. */
final class RoadmapSubject implements Attachable
{
    public function __construct(private readonly RoadmapCatalog $catalog) {}

    public function type(): string
    {
        return 'roadmap';
    }

    public function visible(array $ids): array
    {
        $ids = array_values(array_unique(array_map('intval', $ids)));
        if ($ids === []) {
            return [];
        }

        return $this->catalog->applyVisible(DB::table('roadmaps as r')->leftJoin('users as u', 'u.id', '=', 'r.created_by'))->whereIn('r.id', $ids)->whereNull('u.banned_at')->pluck('r.id')->map(fn ($v) => (int) $v)->all();
    }

    /** Only a community author (or the credited author of a promoted roadmap) is notified and earns points; the Pisheyar team does not. */
    public function owner(int $id): ?int
    {
        $r = DB::table('roadmaps')->where('id', $id)->first(['created_by', 'origin', 'promoted_at']);

        return $r === null || $r->created_by === null || ($r->origin !== 'community' && $r->promoted_at === null) ? null : (int) $r->created_by;
    }

    public function url(int $id, string $lang): string
    {
        return ($lang === 'en' ? '/en' : '').'/learn/'.(string) DB::table('roadmaps')->where('id', $id)->value('slug');
    }

    public function label(int $id): string
    {
        $r = DB::table('roadmaps')->where('id', $id)->first(['title_fa', 'title_en']);

        return $r === null ? '' : (string) ($r->title_en !== '' ? $r->title_en : $r->title_fa);
    }
}
