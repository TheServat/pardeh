<?php

namespace App\Domain\Content;

use App\Models\Track;
use App\Models\Video;
use Illuminate\Support\Facades\DB;

final class TrackResolver
{
    /** Finds or creates the (video, kind, language) track; the unique key makes concurrent calls converge. */
    public function resolve(Video $video, int $kind, string $language): Track
    {
        DB::table('tracks')->insertOrIgnore(['video_id' => $video->id, 'kind' => $kind, 'language' => $language, 'created_at' => now(), 'updated_at' => now()]);

        return Track::query()->where(['video_id' => $video->id, 'kind' => $kind, 'language' => $language])->firstOrFail();
    }
}
