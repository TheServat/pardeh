<?php

namespace App\Social;

use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/**
 * The one definition of "may be shown publicly": not hidden, not deleted, owner not banned, owner's profile not hidden, video
 * not hidden. Private library data has no table here. Every public list (feed, profile, leaderboard) starts from these builders.
 */
final class Visibility
{
    /** Visible subtitle/summary revisions with their track and video (aliases r, t, v) and author (u, left join). */
    public static function revisions(): Builder
    {
        return DB::table('revisions as r')->join('tracks as t', 't.id', '=', 'r.track_id')->join('videos as v', 'v.id', '=', 't.video_id')->leftJoin('users as u', 'u.id', '=', 'r.user_id')
            ->whereNull('r.hidden_at')->whereNull('v.hidden_at')->whereIn('t.kind', [1, 2])
            ->where(fn ($q) => $q->whereNull('u.id')->orWhere(fn ($w) => $w->whereNull('u.banned_at')->whereNotExists(fn ($s) => $s->from('hidden_profiles')->whereColumn('hidden_profiles.user_id', 'u.id'))));
    }

    /** Visible playlists (alias p) with their owner (u). */
    public static function playlists(): Builder
    {
        return DB::table('playlists as p')->join('users as u', 'u.id', '=', 'p.user_id')->whereNull('p.hidden_at')->whereNull('u.banned_at')
            ->whereNotExists(fn ($s) => $s->from('hidden_profiles')->whereColumn('hidden_profiles.user_id', 'u.id'));
    }

    /** Public profiles (alias u): not banned, not hidden by staff. */
    public static function users(): Builder
    {
        return DB::table('users as u')->whereNull('u.banned_at')->whereNotExists(fn ($s) => $s->from('hidden_profiles')->whereColumn('hidden_profiles.user_id', 'u.id'));
    }

    public static function profile(int $id): bool
    {
        return self::users()->where('u.id', $id)->exists();
    }
}
