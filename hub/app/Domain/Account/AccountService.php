<?php

namespace App\Domain\Account;

use App\Domain\Content\RevisionService;
use App\Domain\Content\VoteService;
use App\Models\Revision;
use App\Domain\Profile\AvatarService;
use App\Models\User;
use App\Support\Bin;
use Illuminate\Support\Facades\DB;

/** Privacy tools: a full JSON export of the user's data and account deletion (anonymise or delete contributions). */
final class AccountService
{
    public const ANONYMISE = 'anonymise';

    public const DELETE = 'delete';

    public function __construct(private readonly VoteService $votes, private readonly RevisionService $revisions) {}

    /** Streams the export as JSON through `$write`, one section at a time, so large accounts never sit in memory. */
    public function export(User $user, callable $write): void
    {
        $write('{"exported_at":'.json_encode(now()->toIso8601String()).',"profile":'.json_encode(['id' => $user->id, 'name' => $user->name, 'email' => $user->email, 'username' => $user->username, 'phone' => $user->phone, 'messengers' => DB::table('user_identities')->where('user_id', $user->id)->pluck('provider')->all(), 'role' => $user->role,
            'reputation' => $user->reputation, 'created_at' => $user->created_at?->toIso8601String()], JSON_UNESCAPED_UNICODE));
        $section = function (string $name, iterable $rows) use ($write): void {
            $write(',"'.$name.'":[');
            $first = true;
            foreach ($rows as $row) {
                $write(($first ? '' : ',').json_encode($row, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE));
                $first = false;
            }
            $write(']');
        };
        $section('devices', DB::table('devices')->where('user_id', $user->id)->get(['id', 'name', 'platform', 'last_sync_at', 'created_at', 'revoked_at'])->all());
        $section('votes', DB::table('votes')->where('user_id', $user->id)->get(['revision_id', 'stars', 'created_at'])->all());
        $section('selections', DB::table('user_selections')->where('user_id', $user->id)->get()->all());
        $section('playlists', DB::table('playlists')->where('user_id', $user->id)->get()->map(fn ($p) => (array) $p + ['items' => DB::table('playlist_items')->where('playlist_id', $p->id)->orderBy('position')->get()->all()])->all());
        $section('revisions', (function () use ($user) {
            foreach (DB::table('revisions')->where('user_id', $user->id)->orderBy('id')->cursor() as $r) {
                yield ['id' => $r->id, 'track_id' => $r->track_id, 'parent_id' => $r->parent_id, 'size' => $r->size, 'meta' => json_decode((string) $r->meta, true), 'created_at' => $r->created_at];
            }
        })());
        $section('reports', DB::table('reports')->where('user_id', $user->id)->get(['reason', 'note', 'status', 'created_at'])->all());
        $section('sync_records', (function () use ($user) {
            foreach (DB::table('sync_records')->where('user_id', $user->id)->orderBy('server_seq')->cursor() as $r) {
                yield ['collection' => $r->collection, 'record_id' => $r->record_id, 'deleted' => (bool) $r->deleted, 'hlc' => $r->hlc, 'device_id' => $r->device_id,
                    'data' => $r->data === null ? null : json_decode((string) gzdecode(Bin::r($r->data)), true)];
            }
        })());
        $section('library_videos', (function () use ($user) {
            foreach (DB::table('private_videos')->where('user_id', $user->id)->orderBy('server_seq')->cursor() as $v) {
                yield ['yt_id' => $v->yt_id, 'deleted' => (bool) $v->deleted, 'hlc' => $v->hlc, 'device_id' => $v->device_id, 'title' => $v->title, 'channel' => $v->channel,
                    'duration_s' => $v->duration_s, 'thumbnail_url' => $v->thumbnail_url, 'languages' => json_decode((string) $v->languages, true),
                    'active' => json_decode((string) $v->active, true), 'position_s' => $v->position_s, 'watched' => $v->watched];
            }
        })());
        $section('library_tracks', (function () use ($user) {
            foreach (DB::table('private_tracks')->where('user_id', $user->id)->orderBy('server_seq')->cursor() as $t) {
                yield ['yt_id' => $t->yt_id, 'lang' => $t->lang, 'track_id' => $t->track_id, 'deleted' => (bool) $t->deleted, 'hlc' => $t->hlc, 'device_id' => $t->device_id,
                    'meta' => json_decode((string) $t->meta, true), 'content' => $t->content === null ? null : gzdecode(Bin::r($t->content))];
            }
        })());
        $write('}');
    }

    /**
     * Deletes the account and all private data. Public contributions are either anonymised (kept, author removed) or
     * deleted. A revision that other people forked cannot be deleted (their copies are stored as patches against it),
     * so it is anonymised even in delete mode. The user's votes are retracted so scores stay correct.
     */
    public function delete(User $user, string $mode): void
    {
        DB::transaction(function () use ($user, $mode): void {
            foreach (DB::table('votes')->where('user_id', $user->id)->pluck('revision_id') as $revisionId) {
                $this->votes->retract((int) $revisionId, $user->id);
            }
            if ($mode === self::DELETE) {
                DB::table('playlists')->where('user_id', $user->id)->delete();
                foreach (Revision::query()->where('user_id', $user->id)->orderByDesc('id')->get() as $revision) {
                    $this->revisions->pruneLeaf($revision);
                }
            } else {
                DB::table('playlists')->where('user_id', $user->id)->update(['user_id' => $this->placeholder()->id]);
            }
            DB::table('revisions')->where('user_id', $user->id)->update(['user_id' => null]);
            DB::table('private_tracks')->where('user_id', $user->id)->delete();   // also covered by the cascade; explicit so deletion never depends on FK enforcement
            DB::table('private_videos')->where('user_id', $user->id)->delete();
            $avatar = ($fresh = User::query()->lockForUpdate()->find($user->id)) === null ? null : AvatarService::path($fresh);   // read under the lock, not from a possibly stale model
            DB::table('user_identities')->where('user_id', $user->id)->delete();   // the phone number goes with the user row
            DB::table('messenger_logins')->where('user_id', $user->id)->orWhere('link_user_id', $user->id)->delete();
            DB::table('sessions')->where('user_id', $user->id)->delete();
            $user->tokens()->delete();
            $user->delete();
            if ($avatar !== null) {
                \Illuminate\Support\Facades\Storage::disk(AvatarService::DISK)->delete($avatar);
            }
        });
    }

    private function placeholder(): User
    {
        return User::query()->where('email', 'deleted@oly.invalid')->first()
            ?? User::query()->forceCreate(['name' => 'Deleted user', 'email' => 'deleted@oly.invalid', 'banned_at' => now(), 'role' => User::ROLE_USER]);
    }
}
