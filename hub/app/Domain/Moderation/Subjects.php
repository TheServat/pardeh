<?php

namespace App\Domain\Moderation;

use App\Domain\Content\RevisionReader;
use App\Domain\Content\SubtitleParser;
use App\Domain\Roadmaps\RoadmapBuilder;
use App\Models\Revision;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;

/**
 * The only way content reaches the scanner, and it knows exactly four kinds of public item. Private library tracks and
 * sync records (private_videos, private_tracks, sync_records) have no loader here, by design.
 */
final class Subjects
{
    public const TYPES = ['video', 'revision', 'playlist', 'profile', 'comment', 'roadmap'];

    public const TABLES = ['video' => 'videos', 'revision' => 'revisions', 'playlist' => 'playlists', 'profile' => 'users', 'comment' => 'social_comments', 'roadmap' => 'roadmaps'];

    public function __construct(private readonly RevisionReader $reader) {}

    /** Null when the item is gone, hidden or (for a profile) banned: nothing public is left to scan. */
    public function load(string $type, int $id): ?Subject
    {
        return match ($type) {
            'video' => $this->video($id),
            'revision' => $this->revision($id),
            'playlist' => $this->playlist($id),
            'profile' => $this->profile($id),
            'comment' => $this->comment($id),
            'roadmap' => $this->roadmap($id),
            default => null,
        };
    }

    /** The hash a scan is bound to, without reading the body: used to detect that content changed while it was scanned. */
    public function currentHash(string $type, int $id): ?string
    {
        return $this->load($type, $id)?->hash;
    }

    private function video(int $id): ?Subject
    {
        $v = DB::table('videos')->where('id', $id)->whereNull('hidden_at')->first(['id', 'title', 'channel']);
        if ($v === null) {
            return null;
        }
        $yt = DB::table('video_identifiers')->where(['video_id' => $id, 'type' => 1])->where('value', 'like', 'yt:%')->value('value');

        return new Subject('video', $id, hash('sha256', "v1\n".$v->title."\n".$v->channel), (string) $v->title, trim($v->title."\n".$v->channel), $yt === null ? null : substr((string) $yt, 3));
    }

    private function revision(int $id): ?Subject
    {
        $r = DB::table('revisions')->join('tracks', 'tracks.id', '=', 'revisions.track_id')->join('videos', 'videos.id', '=', 'tracks.video_id')
            ->where('revisions.id', $id)->whereNull('revisions.hidden_at')->first(['revisions.content_hash', 'videos.title', 'tracks.kind']);
        $revision = $r === null ? null : Revision::query()->find($id);
        if ($r === null || $revision === null) {
            return null;
        }
        $raw = $this->reader->fullText($revision);
        $text = (int) $r->kind === 1 ? implode("\n", array_map(fn (array $cue) => SubtitleParser::plain($cue[2]), SubtitleParser::parse($raw))) : $raw;

        return new Subject('revision', $id, bin2hex(Bin::r($r->content_hash)), (string) $r->title, mb_substr($text, 0, (int) config('moderation.scan_chars')));
    }

    private function playlist(int $id): ?Subject
    {
        $p = DB::table('playlists')->where('id', $id)->whereNull('hidden_at')->first(['title', 'description']);
        if ($p === null) {
            return null;
        }
        $items = DB::table('playlist_items')->where('playlist_id', $id)->orderBy('position')->pluck('title')->all();
        $text = trim(($p->description ?? '')."\n".implode("\n", $items));

        return new Subject('playlist', $id, hash('sha256', "p1\n".$p->title."\n".$text), (string) $p->title, mb_substr($text, 0, (int) config('moderation.scan_chars')));
    }

    private function profile(int $id): ?Subject
    {
        $u = DB::table('users')->where('id', $id)->whereNull('banned_at')->first(['name', 'username']);
        if ($u === null || DB::table('hidden_profiles')->where('user_id', $id)->exists()) {
            return null;
        }

        return new Subject('profile', $id, hash('sha256', "u1\n".$u->name."\n".$u->username), (string) ($u->username ?? $u->name), (string) ($u->username !== null ? $u->name : ''));
    }

    /** A published, visible roadmap; its hash covers every piece of author text, so an edit is rescanned. Drafts are private and never loaded. */
    private function roadmap(int $id): ?Subject
    {
        $r = DB::table('roadmaps')->where('id', $id)->where('published', true)->whereNull('hidden_at')->first(['title_en', 'title_fa']);
        if ($r === null) {
            return null;
        }
        $text = implode("\n", app(RoadmapBuilder::class)->texts($id));

        return new Subject('roadmap', $id, hash('sha256', "rm1\n".$text), (string) ($r->title_en !== '' ? $r->title_en : $r->title_fa), mb_substr($text, 0, (int) config('moderation.scan_chars')));
    }

    /** A visible community comment (not hidden, not deleted, author not banned). Its hash covers the body, so an edit is rescanned. */
    private function comment(int $id): ?Subject
    {
        $c = DB::table('social_comments')->join('users', 'users.id', '=', 'social_comments.user_id')->where('social_comments.id', $id)
            ->whereNull('social_comments.hidden_at')->whereNull('social_comments.deleted_at')->whereNull('users.banned_at')->first(['social_comments.body']);

        return $c === null ? null : new Subject('comment', $id, hash('sha256', "c1\n".$c->body), '', mb_substr((string) $c->body, 0, (int) config('moderation.scan_chars')));
    }
}
