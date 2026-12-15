<?php

namespace App\Http\Controllers\Admin;

use App\Domain\Content\RevisionReader;
use App\Domain\Content\SubtitleParser;
use App\Domain\Moderation\Actions;
use App\Domain\Moderation\ContentBrowser;
use App\Domain\Moderation\Provider\YoutubeMetadata;
use App\Domain\Moderation\StateChanged;
use App\Domain\Moderation\Subjects;
use App\Http\Controllers\Controller;
use App\Models\Revision;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\View\View;
use InvalidArgumentException;

/** Content browser: videos, subtitle revisions, playlists and public profiles. Moderators hide and restore; only admins delete. */
class ContentController extends Controller
{
    private const CUE_PREVIEW = 60;

    public function index(Request $request, ContentBrowser $browser): View
    {
        $type = $this->type((string) $request->query('type', 'video'));
        $d = $request->validate(['q' => ['nullable', 'string', 'max:100'], 'status' => ['nullable', 'in:all,visible,hidden,flagged']]);

        return view('admin.content.index', ['type' => $type, 'q' => trim((string) ($d['q'] ?? '')), 'status' => $d['status'] ?? 'all', 'rows' => $browser->paginate($type, trim((string) ($d['q'] ?? '')), $d['status'] ?? 'all')]);
    }

    public function show(string $type, int $id, RevisionReader $reader, YoutubeMetadata $youtube, Subjects $subjects): View
    {
        $type = $this->type($type);
        $data = ['type' => $type, 'id' => $id, 'flags' => DB::table('moderation_flags')->where(['subject_type' => $type, 'subject_id' => $id])->orderByDesc('id')->limit(50)->get()
            ->map(fn ($f) => $f->evidence === null ? $f : tap($f, fn ($x) => $x->evidence = json_decode((string) $x->evidence, true))),
            'reports' => DB::table('reports')->where(['video' => 'video_id', 'revision' => 'revision_id', 'playlist' => 'playlist_id', 'profile' => 'profile_id', 'comment' => 'comment_id', 'roadmap' => 'roadmap_id'][$type], $id)->orderByDesc('id')->limit(50)->get(),
            'history' => DB::table('audit_log')->leftJoin('users', 'users.id', '=', 'audit_log.actor_id')->where(['subject_type' => $type, 'subject_id' => (string) $id])->orderByDesc('audit_log.id')->limit(20)->get(['audit_log.*', 'users.name as actor'])];
        $data += match ($type) {
            'video' => $this->video($id, $youtube, $subjects),
            'revision' => $this->revision($id, $reader),
            'playlist' => $this->playlist($id),
            'comment' => $this->comment($id),
            'roadmap' => $this->roadmap($id),
            default => $this->profile($id),
        };

        return view('admin.content.show', $data);
    }

    public function act(Request $request, Actions $actions, string $type, int $id, string $action): RedirectResponse
    {
        $type = $this->type($type);
        abort_unless(in_array($action, ['hide', 'restore', 'dismiss', 'delete'], true), 404);
        abort_if($action === 'delete' && ! $request->user()->isAdmin(), 403);
        $d = $request->validate(['expected_hidden' => ['nullable', 'in:0,1'], 'reason' => [$action === 'delete' ? 'required' : 'nullable', 'string', 'max:300']]);

        $error = $this->perform($request, $actions, $type, $id, $action, isset($d['expected_hidden']) ? (bool) (int) $d['expected_hidden'] : null, $d['reason'] ?? null);

        return $action === 'delete' && $error === null ? redirect('/admin/content?type='.$type)->with('status', 'saved') : back()->with($error === null ? 'status' : 'mod_error', $error ?? 'saved');
    }

    /** Bulk hide / restore / dismiss (moderators) or delete (admins, own route). Always asks for confirmation first. */
    public function bulk(Request $request, Actions $actions): View|RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:'.implode(',', Subjects::TYPES)], 'ids' => ['required', 'array', 'min:1', 'max:100'], 'ids.*' => ['integer', 'min:1'],
            'action' => ['required', 'in:hide,restore,dismiss,delete'], 'reason' => ['nullable', 'string', 'max:300'], 'confirm' => ['nullable', 'boolean']]);
        $delete = $d['action'] === 'delete';
        abort_unless($delete === $request->routeIs('admin.content.bulk-delete'), 404);   // delete lives on its own, admin-only, password-gated route
        $ids = array_values(array_unique(array_map('intval', $d['ids'])));
        if (! $request->boolean('confirm') || ($delete && trim((string) ($d['reason'] ?? '')) === '')) {
            return view('admin.content.confirm', ['type' => $d['type'], 'ids' => $ids, 'action' => $d['action'], 'delete' => $delete, 'needReason' => $delete && $request->boolean('confirm')]);
        }
        $done = 0;
        $skipped = 0;
        foreach ($ids as $id) {
            $this->perform($request, $actions, $d['type'], $id, $d['action'], null, $d['reason'] ?? null) === null ? $done++ : $skipped++;
        }

        return redirect('/admin/content?type='.$d['type'])->with('status', 'saved')->with('mod_bulk', ['done' => $done, 'skipped' => $skipped]);
    }

    /** One action; returns an error key for the flash message or null on success. */
    private function perform(Request $request, Actions $actions, string $type, int $id, string $action, ?bool $expectedHidden, ?string $reason): ?string
    {
        try {
            match ($action) {
                'hide' => $actions->setHidden($request->user(), $type, $id, true, $expectedHidden),
                'restore' => $actions->setHidden($request->user(), $type, $id, false, $expectedHidden),
                'dismiss' => $actions->dismiss($request->user(), $type, $id),
                'delete' => $actions->delete($request->user(), $type, $id, (string) $reason),
                default => null,
            };
        } catch (StateChanged) {
            return 'changed';
        } catch (InvalidArgumentException) {
            return 'missing';
        }

        return null;
    }

    private function type(string $type): string
    {
        abort_unless(in_array($type, Subjects::TYPES, true), 404);

        return $type;
    }

    /** @return array<string, mixed> */
    private function video(int $id, YoutubeMetadata $youtube, Subjects $subjects): array
    {
        $video = DB::table('videos')->where('id', $id)->first() ?? abort(404);
        $tracks = DB::table('tracks')->where('video_id', $id)->get();
        $revisions = DB::table('revisions')->leftJoin('users', 'users.id', '=', 'revisions.user_id')->whereIn('track_id', $tracks->pluck('id'))->orderByDesc('revisions.id')->limit(50)
            ->get(['revisions.id', 'revisions.track_id', 'revisions.hidden_at', 'revisions.created_at', 'users.name as author']);
        $yt = $youtube->enabled() ? $subjects->load('video', $id)?->youtubeId : null;

        return ['video' => $video, 'tracks' => $tracks->keyBy('id'), 'revisions' => $revisions, 'hidden' => $video->hidden_at !== null, 'yt' => $yt !== null ? rescue(fn () => $youtube->metadata($yt), null, false) : null,
            'uploader_id' => $video->created_by];
    }

    /** @return array<string, mixed> */
    private function revision(int $id, RevisionReader $reader): array
    {
        $rev = Revision::query()->find($id) ?? abort(404);
        $track = DB::table('tracks')->where('id', $rev->track_id)->first();
        $video = DB::table('videos')->where('id', $track->video_id)->first(['id', 'title']);
        $cues = [];
        $text = '';
        try {
            if ($track->kind === 1) {
                $cues = array_slice($reader->cues($rev), 0, self::CUE_PREVIEW);
            } else {
                $text = mb_substr($reader->fullText($rev), 0, 4000);
            }
        } catch (\Throwable) {
            $text = '';
        }

        return ['revision' => $rev, 'track' => $track, 'video' => $video, 'cues' => $cues, 'text' => $text, 'author' => $rev->user_id ? DB::table('users')->where('id', $rev->user_id)->value('name') : null,
            'hidden' => $rev->hidden_at !== null, 'uploader_id' => $rev->user_id, 'plain' => fn (string $s) => SubtitleParser::plain($s)];
    }

    /** @return array<string, mixed> */
    private function playlist(int $id): array
    {
        $p = DB::table('playlists')->leftJoin('users', 'users.id', '=', 'playlists.user_id')->where('playlists.id', $id)->first(['playlists.*', 'users.name as author']) ?? abort(404);

        return ['playlist' => $p, 'items' => DB::table('playlist_items')->where('playlist_id', $id)->orderBy('position')->limit(200)->get(), 'hidden' => $p->hidden_at !== null, 'uploader_id' => $p->user_id];
    }

    /** @return array<string, mixed> */
    private function profile(int $id): array
    {
        $u = DB::table('users')->where('id', $id)->first(['id', 'name', 'reputation', 'banned_at', 'created_at']) ?? abort(404);

        return ['user' => $u, 'hidden' => DB::table('hidden_profiles')->where('user_id', $id)->exists(), 'uploader_id' => $u->id,
            'counts' => ['revisions' => DB::table('revisions')->where('user_id', $id)->count(), 'playlists' => DB::table('playlists')->where('user_id', $id)->count()]];
    }

    /** @return array<string, mixed> */
    private function roadmap(int $id): array
    {
        $r = DB::table('roadmaps')->leftJoin('users', 'users.id', '=', 'roadmaps.created_by')->where('roadmaps.id', $id)->first(['roadmaps.*', 'users.name as author']) ?? abort(404);

        return ['roadmap' => $r, 'steps' => DB::table('roadmap_steps')->where('roadmap_id', $id)->count(), 'hidden' => $r->hidden_at !== null, 'uploader_id' => $r->created_by];
    }

    /** @return array<string, mixed> */
    private function comment(int $id): array
    {
        $c = DB::table('social_comments')->join('users', 'users.id', '=', 'social_comments.user_id')->where('social_comments.id', $id)->first(['social_comments.*', 'users.name as author']) ?? abort(404);

        return ['comment' => $c, 'hidden' => $c->hidden_at !== null, 'uploader_id' => $c->user_id];
    }
}
