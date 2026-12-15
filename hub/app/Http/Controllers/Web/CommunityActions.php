<?php

namespace App\Http\Controllers\Web;

use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Content\InvalidContent;
use App\Domain\Content\RevisionReader;
use App\Domain\Content\RevisionService;
use App\Domain\Content\SubtitleParser;
use App\Domain\Content\VoteService;
use App\Domain\Moderation\ReportService;
use App\Http\Controllers\Controller;
use App\Models\Revision;
use App\Models\Track;
use App\Models\User;
use App\Models\Video;
use App\Social\Avatar;
use App\Social\Comments;
use App\Social\Counters;
use App\Social\Follows;
use App\Social\Marks;
use App\Social\Profiles;
use App\Social\Registry;
use App\Social\SocialException;
use App\Social\Visibility;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;
use Illuminate\View\View;

/** The write side of the community pages: reactions, comments, follows, ratings, forks, reports, downloads, "my shared work". */
class CommunityActions extends Controller
{
    private const MARK_TYPES = ['revision', 'playlist', 'video', 'roadmap'];

    private const COMMENT_TYPES = ['revision', 'playlist', 'video', 'profile', 'roadmap'];

    /** Like or save with the wanted end state (`on`), so repeats and retries end the same. */
    public function mark(Request $request, Marks $marks): JsonResponse|RedirectResponse
    {
        $d = $request->validate(['kind' => ['required', 'in:like,save'], 'type' => ['required', 'in:'.implode(',', self::MARK_TYPES)], 'id' => ['required', 'integer', 'min:1'], 'on' => ['required', 'boolean']]);
        try {
            $marks->set($request->user(), $d['kind'], $d['type'], (int) $d['id'], $request->boolean('on'));
        } catch (SocialException $e) {
            return $this->fail($request, $e);
        }
        $count = Counters::many($d['type'], [(int) $d['id']])[(int) $d['id']][Marks::KINDS[$d['kind']]];

        return $request->expectsJson() ? response()->json(['on' => $request->boolean('on'), 'count' => $count]) : back();
    }

    public function follow(Request $request, Follows $follows): JsonResponse|RedirectResponse
    {
        $d = $request->validate(['user' => ['required', 'integer', 'min:1'], 'on' => ['required', 'boolean']]);
        try {
            $follows->set($request->user(), (int) $d['user'], $request->boolean('on'));
        } catch (SocialException $e) {
            return $this->fail($request, $e);
        }

        return $request->expectsJson() ? response()->json(['on' => $request->boolean('on'), 'followers' => Counters::many('profile', [(int) $d['user']])[(int) $d['user']]['followers']]) : back();
    }

    /** New accounts must solve the Kelid puzzle before commenting; everyone is rate limited by the route middleware. */
    public function comment(Request $request, Comments $comments, CaptchaVerifier $captcha): RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:'.implode(',', self::COMMENT_TYPES)], 'id' => ['required', 'integer', 'min:1'], 'body' => ['required', 'string', 'max:1000'], 'parent_id' => ['nullable', 'integer', 'min:1']]);
        $user = $request->user();
        if ($this->isNewAccount($user) && ! $captcha->verify((string) $request->input('kelid_token', ''), 'comment', (string) $request->ip())) {
            return back()->withInput()->with('community_error', 'captcha');
        }
        try {
            $id = $comments->add($user, $d['type'], (int) $d['id'], $d['body'], isset($d['parent_id']) ? (int) $d['parent_id'] : null);
        } catch (SocialException $e) {
            return $this->fail($request, $e);
        }

        return redirect(url()->previous().'#comment-'.$id);
    }

    public function commentEdit(Request $request, Comments $comments, int $comment): RedirectResponse
    {
        $d = $request->validate(['body' => ['required', 'string', 'max:1000']]);
        try {
            $comments->edit($request->user(), $comment, $d['body']);
        } catch (SocialException $e) {
            return $this->fail($request, $e);
        }

        return back();
    }

    public function commentDelete(Request $request, Comments $comments, int $comment): RedirectResponse
    {
        try {
            $comments->delete($request->user(), $comment);
        } catch (SocialException $e) {
            return $this->fail($request, $e);
        }

        return back();
    }

    /** Star rating through the same rules as the API (verified, not your own, not hidden). */
    public function vote(Request $request, VoteService $votes): RedirectResponse
    {
        $d = $request->validate(['revision' => ['required', 'integer', 'min:1'], 'stars' => ['required', 'integer', 'between:1,5']]);
        $revision = Revision::query()->find($d['revision']) ?? abort(404);
        abort_unless(Visibility::revisions()->where('r.id', $revision->id)->exists(), 404);
        if (Gate::forUser($request->user())->denies('vote', $revision)) {
            return back()->with('community_error', 'not_allowed');
        }
        try {
            $votes->vote($revision->id, $request->user(), (int) $d['stars']);
        } catch (InvalidContent) {
            return back()->with('community_error', 'not_found');
        }

        return back()->with('community_ok', true);
    }

    public function forkForm(Request $request, int $revision, string $lang, RevisionReader $reader): View
    {
        app()->setLocale($lang === 'en' ? 'en' : 'fa');
        $rev = Revision::query()->findOrFail($revision);
        abort_unless(Visibility::revisions()->where('r.id', $revision)->where('t.kind', 1)->exists(), 404);
        Gate::forUser($request->user())->authorize('contribute', Video::class);

        return view('community.fork', ['rev' => $rev, 'text' => $reader->fullText($rev), 'lang' => $lang, 'p' => $lang === 'en' ? '/en' : '',
            'title' => (string) DB::table('tracks')->join('videos', 'videos.id', '=', 'tracks.video_id')->where('tracks.id', $rev->track_id)->value('videos.title')]);
    }

    /** Publishes a fork through the same service as the API: locked track, deduplicated by content hash, validated cues. */
    public function fork(Request $request, RevisionService $revisions, int $revision): RedirectResponse
    {
        $d = $request->validate(['content' => ['required', 'string', 'max:'.(int) config('hub.limits.upload_bytes')]]);
        $parent = Revision::query()->findOrFail($revision);
        abort_unless(Visibility::revisions()->where('r.id', $revision)->where('t.kind', 1)->exists(), 404);
        $track = Track::query()->findOrFail($parent->track_id);
        Gate::authorize('contribute', Video::class);
        try {
            $result = $revisions->store($track, $request->user()->id, $d['content'], $parent->id, ['source' => 'web']);
        } catch (InvalidContent $e) {
            return back()->withInput()->withErrors(['content' => $e->getMessage()]);
        }

        return redirect('/community/revision/'.$result['revision']->id)->with($result['created'] ? 'community_ok' : 'community_error', $result['created'] ? true : 'unchanged');
    }

    /** Anonymous or signed in; anonymous reporters must pass the Kelid puzzle. Duplicates are merged; the answer is always neutral. */
    public function report(Request $request, ReportService $reports, CaptchaVerifier $captcha): RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:revision,video,playlist,profile,comment,roadmap'], 'id' => ['required', 'integer', 'min:1'], 'reason' => ['required', 'in:'.implode(',', ReportService::REASONS)], 'note' => ['nullable', 'string', 'max:500']]);
        $user = $request->user();
        if ($user === null && ! $captcha->verify((string) $request->input('kelid_token', ''), 'report', (string) $request->ip())) {
            return back()->withInput()->with('community_error', 'captcha');
        }
        $id = (int) $d['id'];
        $exists = $d['type'] === 'comment' ? DB::table('social_comments')->where('id', $id)->whereNull('deleted_at')->exists() : Registry::visible($d['type'], $id);
        if ($exists) {   // reporting something already gone looks identical to the reporter
            $reports->file($user?->id, (string) $request->ip(), [$d['type'].'_id' => $id], $d['reason'], $d['note'] ?? null);
        }

        return back()->with('community_reported', true);
    }

    public function saveBio(Request $request): RedirectResponse
    {
        $d = $request->validate(['bio' => ['nullable', 'string', 'max:300']]);
        try {
            Profiles::saveBio($request->user(), (string) ($d['bio'] ?? ''));
        } catch (SocialException $e) {
            return $this->fail($request, $e);
        }

        return back()->with('status', 'saved');
    }

    /** "My shared work": delete an own playlist or a leaf revision nobody uses. */
    public function unshare(Request $request, RevisionService $revisions): RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:revision,playlist'], 'id' => ['required', 'integer', 'min:1']]);
        $user = $request->user();
        if ($d['type'] === 'playlist') {
            DB::table('playlists')->where(['id' => $d['id'], 'user_id' => $user->id])->delete();

            return back()->with('status', 'saved');
        }
        $revision = Revision::query()->where(['id' => $d['id'], 'user_id' => $user->id])->first();
        if ($revision === null) {
            return back();
        }

        return $revisions->pruneLeaf($revision) ? back()->with('status', 'saved') : back()->with('community_error', 'cannot_remove');
    }

    /** The revision as a file. Hidden or deleted revisions are 404; the content is public by design. */
    public function download(RevisionReader $reader, int $revision, string $format): Response
    {
        abort_unless(in_array($format, ['vtt', 'srt'], true), 404);
        abort_unless(Visibility::revisions()->where('r.id', $revision)->where('t.kind', 1)->exists(), 404);
        $rev = Revision::query()->findOrFail($revision);
        $body = $format === 'vtt' ? $reader->fullText($rev) : $this->srt($reader->cues($rev));

        return response($body, 200, ['Content-Type' => ($format === 'vtt' ? 'text/vtt' : 'application/x-subrip').'; charset=utf-8', 'Content-Disposition' => 'attachment; filename="oly-'.$revision.'.'.$format.'"', 'X-Content-Type-Options' => 'nosniff']);
    }

    public function avatar(int $user): RedirectResponse
    {
        return redirect(Avatar::url($user), 301);   // old links: the one avatar controller serves presets, uploads and initials
    }

    /** @param list<array{0: int, 1: int, 2: string}> $cues */
    private function srt(array $cues): string
    {
        $t = fn (int $ms): string => sprintf('%02d:%02d:%02d,%03d', intdiv($ms, 3600000), intdiv($ms, 60000) % 60, intdiv($ms, 1000) % 60, $ms % 1000);
        $out = '';
        foreach ($cues as $i => [$start, $end, $text]) {
            $out .= ($i + 1)."\n".$t($start).' --> '.$t($end)."\n".SubtitleParser::plain($text)."\n\n";
        }

        return $out;
    }

    private function isNewAccount(User $user): bool
    {
        return $user->created_at !== null && $user->created_at->gt(now()->subDays((int) config('social.new_account_days'))) && $user->reputation < 5;
    }

    private function fail(Request $request, SocialException $e): JsonResponse|RedirectResponse
    {
        return $request->expectsJson() ? response()->json(['error' => $e->key], 422) : back()->with('community_error', $e->key);
    }
}
