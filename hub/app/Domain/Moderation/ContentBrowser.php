<?php

namespace App\Domain\Moderation;

use Illuminate\Contracts\Pagination\LengthAwarePaginator;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/** Searchable, filterable, paginated lists of public content for staff. One query per page, flag counts as subselects. */
final class ContentBrowser
{
    public const PER_PAGE = 30;

    public static function like(string $q): string
    {
        return '%'.addcslashes($q, '%_\\').'%';
    }

    /** @param  string  $status  all, visible, hidden or flagged
     * @return LengthAwarePaginator<int, \stdClass> */
    public function paginate(string $type, string $q = '', string $status = 'all'): LengthAwarePaginator
    {
        $flags = fn (string $col) => "(select count(*) from moderation_flags f where f.subject_type = '$type' and f.subject_id = $col and f.status = 'open') as open_flags";
        $query = match ($type) {
            'video' => DB::table('videos')->selectRaw('videos.id, videos.title as label, videos.channel as sub, videos.hidden_at, videos.created_at, '.$flags('videos.id'))
                ->when($q !== '', fn (Builder $b) => $b->where(fn ($w) => $w->where('videos.title', 'like', self::like($q))->orWhere('videos.channel', 'like', self::like($q)))),
            'revision' => DB::table('revisions')->join('tracks', 'tracks.id', '=', 'revisions.track_id')->join('videos', 'videos.id', '=', 'tracks.video_id')->leftJoin('users', 'users.id', '=', 'revisions.user_id')
                ->selectRaw('revisions.id, videos.title as label, tracks.language as sub, revisions.hidden_at, revisions.created_at, users.name as author, '.$flags('revisions.id'))
                ->when($q !== '', fn (Builder $b) => $b->where(fn ($w) => $w->where('videos.title', 'like', self::like($q))->orWhere('users.name', 'like', self::like($q))->orWhere('tracks.language', $q))),
            'playlist' => DB::table('playlists')->leftJoin('users', 'users.id', '=', 'playlists.user_id')
                ->selectRaw('playlists.id, playlists.title as label, users.name as sub, playlists.hidden_at, playlists.created_at, '.$flags('playlists.id'))
                ->when($q !== '', fn (Builder $b) => $b->where(fn ($w) => $w->where('playlists.title', 'like', self::like($q))->orWhere('playlists.description', 'like', self::like($q)))),
            'profile' => DB::table('users')->leftJoin('hidden_profiles', 'hidden_profiles.user_id', '=', 'users.id')
                ->selectRaw('users.id, users.name as label, users.reputation as sub, hidden_profiles.hidden_at, users.created_at, '.$flags('users.id'))
                ->where(fn ($w) => $w->where('users.reputation', '>', 0)->orWhereExists(fn ($s) => $s->from('revisions')->whereColumn('revisions.user_id', 'users.id'))->orWhereExists(fn ($s) => $s->from('playlists')->whereColumn('playlists.user_id', 'users.id')))
                ->when($q !== '', fn (Builder $b) => $b->where('users.name', 'like', self::like($q))),
            'comment' => DB::table('social_comments')->join('users', 'users.id', '=', 'social_comments.user_id')
                ->selectRaw('social_comments.id, social_comments.body as label, users.name as sub, social_comments.hidden_at, social_comments.created_at, '.$flags('social_comments.id'))
                ->when($q !== '', fn (Builder $b) => $b->where('social_comments.body', 'like', self::like($q))),
            'roadmap' => DB::table('roadmaps')->leftJoin('users', 'users.id', '=', 'roadmaps.created_by')
                ->selectRaw("roadmaps.id, case when roadmaps.title_en <> '' then roadmaps.title_en else roadmaps.title_fa end as label, roadmaps.origin as sub, roadmaps.hidden_at, roadmaps.created_at, users.name as author, ".$flags('roadmaps.id'))
                ->where('roadmaps.published', true)
                ->when($q !== '', fn (Builder $b) => $b->where(fn ($w) => $w->where('roadmaps.title_en', 'like', self::like($q))->orWhere('roadmaps.title_fa', 'like', self::like($q)))),
            default => throw new \InvalidArgumentException('Unknown content type'),
        };
        $table = $type === 'profile' ? 'hidden_profiles.hidden_at' : Subjects::TABLES[$type].'.hidden_at';
        $idCol = Subjects::TABLES[$type].'.id';
        match ($status) {
            'visible' => $query->whereNull($table),
            'hidden' => $query->whereNotNull($table),
            'flagged' => $query->whereRaw("exists (select 1 from moderation_flags f where f.subject_type = '$type' and f.subject_id = $idCol and f.status = 'open')"),
            default => null,
        };

        return $query->orderByDesc($idCol)->paginate(self::PER_PAGE)->withQueryString();
    }
}
