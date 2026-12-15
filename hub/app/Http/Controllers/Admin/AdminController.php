<?php

namespace App\Http\Controllers\Admin;

use App\Domain\Admin\Moderation;
use App\Domain\Profile\AvatarService;
use App\Domain\Admin\UserBans;
use App\Domain\Moderation\Scanner;
use App\Domain\Moderation\Stats;
use App\Domain\Releases\ReleaseCatalog;
use App\Domain\Releases\ReleaseSync;
use App\Domain\Site\Audit;
use App\Domain\Site\Cms;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use App\Http\Controllers\Web\SiteController;
use App\Models\User;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Illuminate\Validation\ValidationException;
use Illuminate\View\View;
use InvalidArgumentException;

/** The admin area. Role checks, 2FA and recent-password checks are route middleware; every change is audited. */
class AdminController extends Controller
{
    public function dashboard(): View
    {
        $count = fn (string $t) => DB::table($t)->count();

        return view('admin.dashboard', [
            'stats' => ['users' => $count('users'), 'videos' => $count('videos'), 'revisions' => $count('revisions'), 'playlists' => $count('playlists'), 'devices' => DB::table('devices')->whereNull('revoked_at')->count(), 'open_reports' => DB::table('reports')->where('status', 'open')->count()],
            'release' => app(ReleaseCatalog::class)->latest(),
            'moderation' => app(Stats::class)->summary(app(Scanner::class)),
        ]);
    }

    // ---- landing content -------------------------------------------------------------------------------------

    public function cms(string $lang): View
    {
        abort_unless(in_array($lang, Cms::LANGS, true), 404);

        return view('admin.cms', ['lang' => $lang, 'json' => json_encode(Cms::draft($lang), JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), 'hasDraft' => Cms::hasDraft($lang)]);
    }

    public function cmsSave(Request $request, string $lang): RedirectResponse
    {
        abort_unless(in_array($lang, Cms::LANGS, true), 404);
        $raw = (string) $request->validate(['content' => ['required', 'string', 'max:80000']])['content'];
        try {
            $data = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
            Cms::saveDraft($lang, is_array($data) ? $data : [], $request->user());
        } catch (\JsonException|InvalidArgumentException $e) {
            throw ValidationException::withMessages(['content' => $e->getMessage()]);
        }

        return back()->with('status', 'saved');
    }

    public function cmsPublish(Request $request, string $lang): RedirectResponse
    {
        abort_unless(in_array($lang, Cms::LANGS, true), 404);
        try {
            Cms::publish($lang, $request->user());
        } catch (InvalidArgumentException $e) {
            throw ValidationException::withMessages(['content' => $e->getMessage()]);
        }

        return back()->with('status', 'saved');
    }

    public function cmsDiscard(Request $request, string $lang): RedirectResponse
    {
        abort_unless(in_array($lang, Cms::LANGS, true), 404);
        Cms::discardDraft($lang, $request->user());

        return back()->with('status', 'saved');
    }

    /** The draft rendered exactly as visitors would see it. Never cached (admin routes are private/no-store). */
    public function cmsPreview(string $lang): View
    {
        abort_unless(in_array($lang, Cms::LANGS, true), 404);

        return app(SiteController::class)->renderLanding(app(ReleaseCatalog::class), $lang, Cms::draft($lang));
    }

    // ---- settings --------------------------------------------------------------------------------------------

    public function settings(): View
    {
        return view('admin.settings', ['s' => Settings::all()]);
    }

    public function settingsSave(Request $request): RedirectResponse
    {
        $d = $request->validate([
            'site_name' => ['required', 'string', 'max:60'], 'org_name' => ['required', 'string', 'max:80'], 'repo_url' => ['required', 'url:https', 'max:200'],
            'contact_email' => ['nullable', 'email', 'max:190'], 'play_url' => ['nullable', 'url:https', 'max:200', 'regex:~^https://play\.google\.com/~'], 'social' => ['nullable', 'string', 'max:3000'], 'robots_extra' => ['nullable', 'string', 'max:2000'], 'llms_text' => ['nullable', 'string', 'max:4000'],
            'captcha_level' => ['required', 'in:easy,normal,hard'],
        ]);
        $social = trim((string) ($d['social'] ?? '')) === '' ? [] : json_decode((string) $d['social'], true);
        $valid = is_array($social) && array_reduce($social, fn ($ok, $i) => $ok && is_array($i) && is_string($i['label'] ?? null) && filter_var($i['url'] ?? '', FILTER_VALIDATE_URL) !== false && str_starts_with((string) $i['url'], 'https://'), true);
        if (! $valid) {
            throw ValidationException::withMessages(['social' => 'Social links must be a JSON list of {"label": "...", "url": "https://..."}']);
        }
        $by = $request->user();
        $map = ['site.name' => $d['site_name'], 'site.org_name' => $d['org_name'], 'site.repo_url' => $d['repo_url'], 'site.contact_email' => $d['contact_email'] ?? null, 'site.play_url' => (string) ($d['play_url'] ?? ''),
            'site.social' => $social, 'robots.extra' => (string) ($d['robots_extra'] ?? ''), 'llms.text' => (string) ($d['llms_text'] ?? ''), 'captcha.level' => $d['captcha_level']];
        foreach (['signup.enabled', 'google.enabled', 'leaderboard.enabled', 'releases.mirror', 'captcha.signup', 'captcha.login', 'captcha.reset', 'captcha.verify_resend', 'captcha.device', 'captcha.report', 'captcha.contact', 'captcha.costly'] as $flag) {
            $map[$flag] = $request->boolean(str_replace('.', '_', $flag));
        }
        $platforms = [];
        foreach (['windows', 'macos', 'linux', 'android'] as $p) {
            $platforms[$p] = $request->boolean('platform_'.$p);
        }
        $map['releases.platforms'] = $platforms;
        foreach ($map as $key => $value) {
            Settings::set($key, $value, $by);
        }

        return back()->with('status', 'saved');
    }

    // ---- downloads -------------------------------------------------------------------------------------------

    public function releases(): View
    {
        $releases = DB::table('releases')->orderByDesc('published_at')->limit(30)->get();
        $assets = DB::table('release_assets')->whereIn('release_id', $releases->pluck('id'))->orderBy('platform')->get()->groupBy('release_id');

        return view('admin.releases', ['releases' => $releases, 'assets' => $assets]);
    }

    public function releasesSync(Request $request, ReleaseSync $sync): RedirectResponse
    {
        $ok = $sync->sync();
        Audit::log($request->user(), 'release.sync', 'release', '-', null, ['ok' => $ok]);

        return back()->with($ok ? 'status' : 'error', $ok ? 'saved' : 'sync_failed');
    }

    public function releaseFlag(Request $request, int $release): RedirectResponse
    {
        $d = $request->validate(['flag' => ['required', 'in:pinned,hidden']]);
        DB::transaction(function () use ($request, $release, $d): void {
            $row = DB::table('releases')->where('id', $release)->lockForUpdate()->firstOrFail();
            $new = ! (bool) $row->{$d['flag']};
            if ($d['flag'] === 'pinned' && $new) {
                DB::table('releases')->where('pinned', true)->update(['pinned' => false]);   // one pin at a time
            }
            DB::table('releases')->where('id', $release)->update([$d['flag'] => $new]);
            Audit::log($request->user(), 'release.'.$d['flag'], 'release', $release, [$d['flag'] => (bool) $row->{$d['flag']}], [$d['flag'] => $new]);
        });
        Settings::bump();

        return back()->with('status', 'saved');
    }

    public function assetFlag(Request $request, int $asset): RedirectResponse
    {
        $d = $request->validate(['flag' => ['required', 'in:visible,mirror']]);
        $row = DB::table('release_assets')->where('id', $asset)->firstOrFail();
        $new = ! (bool) $row->{$d['flag']};
        DB::table('release_assets')->where('id', $asset)->update([$d['flag'] => $new]);
        Audit::log($request->user(), 'asset.'.$d['flag'], 'release_asset', $asset, [$d['flag'] => (bool) $row->{$d['flag']}], [$d['flag'] => $new]);
        Settings::bump();

        return back()->with('status', 'saved');
    }

    // ---- users -----------------------------------------------------------------------------------------------

    public function users(Request $request): View
    {
        $q = trim((string) $request->query('q', ''));
        $users = User::query()->when($q !== '', fn ($b) => $b->where(fn ($w) => $w->where('email', 'like', '%'.addcslashes($q, '%_\\').'%')->orWhere('username', 'like', '%'.addcslashes($q, '%_\\').'%')->orWhere('name', 'like', '%'.addcslashes($q, '%_\\').'%')))
            ->orderByDesc('id')->paginate(30)->withQueryString();

        return view('admin.users', ['users' => $users, 'q' => $q]);
    }

    public function userRole(Request $request, int $user): RedirectResponse
    {
        $d = $request->validate(['role' => ['required', 'in:user,moderator,admin']]);
        DB::transaction(function () use ($request, $user, $d): void {
            // Lock every admin row so two concurrent demotions cannot remove the last administrator.
            $admins = User::query()->where('role', User::ROLE_ADMIN)->lockForUpdate()->pluck('id')->all();
            $target = User::query()->lockForUpdate()->findOrFail($user);
            if ($target->role === User::ROLE_ADMIN && $d['role'] !== User::ROLE_ADMIN && count($admins) <= 1) {
                throw ValidationException::withMessages(['role' => 'The last administrator cannot be demoted.']);
            }
            if ($d['role'] !== User::ROLE_USER && $target->password === null) {
                // Staff re-enter their password for sensitive actions, so a messenger-only account cannot be staff.
                throw ValidationException::withMessages(['role' => 'Staff accounts need a password; this account signs in with a messenger only.']);
            }
            $before = $target->role;
            $target->forceFill(['role' => $d['role']])->save();
            Audit::log($request->user(), 'user.role', 'user', $target->id, ['role' => $before], ['role' => $d['role']]);
        });

        return back()->with('status', 'saved');
    }

    public function userBan(Request $request, int $user): RedirectResponse
    {
        $d = $request->validate(['ban' => ['required', 'boolean'], 'note' => ['nullable', 'string', 'max:300']]);
        UserBans::set($request->user(), $user, (bool) $d['ban'], $d['note'] ?? null);

        return back()->with('status', 'saved');
    }

    // ---- moderation ------------------------------------------------------------------------------------------

    /** Uploaded avatars waiting for approval (only when the policy is "manual" or the image screen answered "pending"). */
    public function avatars(): View
    {
        return view('admin.avatars', ['users' => User::query()->where('avatar_kind', 'upload')->where('avatar_status', 'pending')->orderBy('id')->limit(100)->get()]);
    }

    public function avatarImage(int $user): \Symfony\Component\HttpFoundation\Response
    {
        $u = User::query()->findOrFail($user);
        $path = AvatarService::path($u);
        abort_if($path === null || $u->avatar_status !== 'pending' || ! Storage::disk(AvatarService::DISK)->exists($path), 404);

        return response(Storage::disk(AvatarService::DISK)->get($path), 200, ['Content-Type' => 'image/webp', 'Cache-Control' => 'private, no-store', 'X-Content-Type-Options' => 'nosniff']);
    }

    public function avatarAct(Request $request, AvatarService $avatars, int $user): RedirectResponse
    {
        $d = $request->validate(['action' => ['required', 'in:approve,reject']]);
        $avatars->decide(User::query()->findOrFail($user), $d['action'] === 'approve', $request->user());

        return back()->with('status', 'saved');
    }

    public function reportAct(Request $request, Moderation $moderation, int $report): RedirectResponse
    {
        $d = $request->validate(['action' => ['required', 'in:hide,dismiss']]);
        $row = DB::table('reports')->where('id', $report)->first();
        abort_if($row === null, 404);
        if ($d['action'] === 'dismiss') {
            $moderation->dismiss($request->user(), $report);
        } else {
            [$type, $id] = match (true) {
                $row->revision_id > 0 => ['revision', $row->revision_id], $row->playlist_id > 0 => ['playlist', $row->playlist_id], default => ['video', $row->video_id],
            };
            $moderation->setHidden($request->user(), $type, (int) $id, true, $report);
        }

        return back()->with('status', 'saved');
    }

    public function restore(Request $request, Moderation $moderation): RedirectResponse
    {
        $d = $request->validate(['type' => ['required', 'in:revision,video,playlist'], 'id' => ['required', 'integer', 'min:1']]);
        try {
            $moderation->setHidden($request->user(), $d['type'], (int) $d['id'], false);
        } catch (InvalidArgumentException) {
            throw ValidationException::withMessages(['id' => 'Not found']);
        }

        return back()->with('status', 'saved');
    }

    public function audit(): View
    {
        $rows = DB::table('audit_log')->leftJoin('users', 'users.id', '=', 'audit_log.actor_id')->orderByDesc('audit_log.id')->limit(200)
            ->get(['audit_log.*', 'users.email as actor_email', 'users.name as actor_name']);

        return view('admin.audit', ['rows' => $rows]);
    }
}
