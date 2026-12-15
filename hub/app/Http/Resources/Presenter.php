<?php

namespace App\Http\Resources;

use App\Models\Revision;
use App\Models\Track;
use App\Models\Video;
use Illuminate\Support\Facades\DB;

/** Shapes domain rows into the API v1 JSON documented in openapi.yaml. */
final class Presenter
{
    /** @return array<string, mixed> */
    public static function video(Video $v): array
    {
        return [
            'id' => $v->id, 'title' => $v->title, 'channel' => $v->channel, 'duration_s' => $v->duration_s, 'platform' => $v->platform,
            'has_subtitle' => (bool) $v->has_subtitle, 'has_summary' => (bool) $v->has_summary, 'created_at' => $v->created_at?->toIso8601String(),
        ];
    }

    /** @return array<string, mixed> */
    public static function track(Track $t): array
    {
        return [
            'id' => $t->id, 'video_id' => $t->video_id, 'kind' => $t->kindName(), 'language' => $t->language, 'default_revision_id' => $t->default_revision_id,
            'revisions_count' => DB::table('revisions')->where('track_id', $t->id)->whereNull('hidden_at')->count(),
        ];
    }

    /** @return array<string, mixed> */
    public static function revision(Revision $r, ?int $defaultId = null): array
    {
        $author = $r->user_id === null ? null : DB::table('users')->where('id', $r->user_id)->first(['id', 'name']);

        return [
            'id' => $r->id, 'track_id' => $r->track_id, 'parent_id' => $r->parent_id,
            'author' => $author === null ? null : ['id' => (int) $author->id, 'name' => $author->name],
            'stars_count' => $r->stars_count, 'stars_average' => $r->stars_count > 0 ? round($r->stars_sum / $r->stars_count, 2) : null,
            'score' => round((float) $r->score, 4), 'size' => $r->size, 'is_default' => $defaultId !== null && $defaultId === $r->id,
            'meta' => $r->meta, 'created_at' => $r->created_at?->toIso8601String(),
        ];
    }
}
