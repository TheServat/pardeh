<?php

namespace App\Social\Subjects;

use App\Social\Attachable;
use App\Social\Name;
use App\Social\Visibility;
use Illuminate\Support\Facades\DB;

/** The built-in subjects: revision, playlist, video and profile. */
final class Content implements Attachable
{
    public function __construct(private readonly string $kind) {}

    public function type(): string
    {
        return $this->kind;
    }

    public function visible(array $ids): array
    {
        $ids = array_values(array_unique(array_map('intval', $ids)));
        if ($ids === []) {
            return [];
        }
        $q = match ($this->kind) {
            'revision' => Visibility::revisions()->whereIn('r.id', $ids)->select('r.id'),
            'playlist' => Visibility::playlists()->whereIn('p.id', $ids)->select('p.id'),
            'video' => DB::table('videos as v')->whereIn('v.id', $ids)->whereNull('v.hidden_at')->select('v.id'),
            default => Visibility::users()->whereIn('u.id', $ids)->select('u.id'),
        };

        return $q->pluck('id')->map(fn ($v) => (int) $v)->all();
    }

    public function owner(int $id): ?int
    {
        $owner = match ($this->kind) {
            'revision' => DB::table('revisions')->where('id', $id)->value('user_id'),
            'playlist' => DB::table('playlists')->where('id', $id)->value('user_id'),
            'profile' => $id,
            default => null,
        };

        return $owner === null ? null : (int) $owner;
    }

    public function url(int $id, string $lang): string
    {
        $p = $lang === 'en' ? '/en' : '';

        return match ($this->kind) {
            'revision' => $p.'/community/revision/'.$id,
            'playlist' => $p.'/community/playlist/'.$id,
            'video' => $p.'/community/video/'.$id,
            default => $p.Name::path($id, DB::table('users')->where('id', $id)->value('username')),
        };
    }

    public function label(int $id): string
    {
        return (string) match ($this->kind) {
            'revision' => DB::table('revisions')->join('tracks', 'tracks.id', '=', 'revisions.track_id')->join('videos', 'videos.id', '=', 'tracks.video_id')->where('revisions.id', $id)->value('videos.title'),
            'playlist' => DB::table('playlists')->where('id', $id)->value('title'),
            'video' => DB::table('videos')->where('id', $id)->value('title'),
            default => (string) DB::table('users')->where('id', $id)->selectRaw('coalesce(username, name) as n')->value('n'),
        };
    }
}
