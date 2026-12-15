<?php

namespace App\Http\Controllers\Web;

use App\Domain\Messenger\IdentityResolver;
use App\Domain\Messenger\LoginRequests;
use App\Domain\Messenger\Phone;
use App\Domain\Messenger\Providers;
use App\Domain\Messenger\TelegramOidc;
use App\Domain\Site\Audit;
use App\Http\Controllers\Controller;
use App\Models\User;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Illuminate\View\View;
use Throwable;

/**
 * Sign-in and account linking with Telegram (OpenID Connect, full-page redirect) and Bale (bot flow). A signed-in
 * visitor starting either one is linking; a guest is signing in. Every state lives in the server-side session, so
 * a link or callback opened in another browser cannot complete anything there (login CSRF / session fixation).
 */
class MessengerAuthController extends Controller
{
    private const PENDING_TTL = 600;

    public function __construct(private readonly IdentityResolver $resolver, private readonly LoginRequests $requests, private readonly TelegramOidc $oidc) {}

    // ---- Telegram (OIDC) -------------------------------------------------------------------------------------------

    public function telegramStart(Request $request): RedirectResponse
    {
        abort_unless(Providers::enabled(Providers::TELEGRAM), 404);
        $secrets = $this->oidc->newSecrets();
        $request->session()->put('tg', $secrets + ['at' => time(), 'link_user_id' => Auth::id()]);

        return redirect()->away($this->oidc->authorizeUrl($secrets));
    }

    public function telegramCallback(Request $request): RedirectResponse
    {
        abort_unless(Providers::enabled(Providers::TELEGRAM), 404);
        $tg = (array) $request->session()->pull('tg', []);   // pulled: a callback URL can be used once
        $linkUserId = $tg['link_user_id'] ?? null;
        $back = fn (string $error) => $this->fail($linkUserId !== null, Providers::TELEGRAM, $error);
        if ($tg === [] || time() - (int) ($tg['at'] ?? 0) > self::PENDING_TTL || ! hash_equals((string) ($tg['state'] ?? ''), (string) $request->query('state', ''))) {
            return $back('err_failed');
        }
        if ($request->query('error') !== null || ! is_string($request->query('code')) || $request->query('code') === '') {
            return $back('err_denied');
        }
        try {
            $claims = $this->oidc->claims((string) $request->query('code'), (string) $tg['verifier'], (string) $tg['nonce']);
        } catch (Throwable $e) {
            Log::warning('telegram sign-in failed', ['error' => $e->getMessage()]);

            return $back('err_unavailable');
        }
        $pid = (string) $claims['sub'];
        $phone = Phone::normalise(isset($claims['phone_number']) ? (string) $claims['phone_number'] : null);   // the user may decline the phone scope
        $name = (string) ($claims['name'] ?? $claims['preferred_username'] ?? '');

        if ($linkUserId !== null) {
            if (Auth::id() !== $linkUserId) {
                return $back('err_failed');
            }
            $r = $this->resolver->link(Auth::user(), Providers::TELEGRAM, $pid, $phone);

            return $this->linkResult($r, Providers::TELEGRAM);
        }
        if (Auth::check()) {
            return redirect('/account');
        }
        $p = $this->resolver->preview(Providers::TELEGRAM, $pid, $phone);
        if (isset($p['error'])) {
            return $back('err_'.$p['error']);
        }
        if ($p['outcome'] === IdentityResolver::LINKED) {
            // The phone is already on an account: show which one before attaching this Telegram account to it.
            $request->session()->put('tg_pending', ['pid' => $pid, 'phone' => $phone, 'name' => $name, 'at' => time()]);

            return redirect('/auth/telegram/confirm');
        }

        return $this->completeLogin($request, $this->resolver->resolve(Providers::TELEGRAM, $pid, $phone, $name, app()->getLocale()), Providers::TELEGRAM);
    }

    public function telegramConfirmShow(Request $request): View|RedirectResponse
    {
        $pending = $this->pending($request);
        if ($pending === null) {
            return redirect('/login');
        }
        $p = $this->resolver->preview(Providers::TELEGRAM, $pending['pid'], $pending['phone']);
        if (! isset($p['user'])) {
            return redirect('/login');
        }

        return view('auth.messenger-confirm', ['account' => IdentityResolver::maskedAccount($p['user']), 'provider' => Providers::TELEGRAM]);
    }

    public function telegramConfirm(Request $request): RedirectResponse
    {
        $pending = $this->pending($request);
        $request->session()->forget('tg_pending');   // single use
        if ($pending === null) {
            return redirect('/login');
        }

        return $this->completeLogin($request, $this->resolver->resolve(Providers::TELEGRAM, $pending['pid'], $pending['phone'], $pending['name'], app()->getLocale()), Providers::TELEGRAM);
    }

    /** @return ?array{pid: string, phone: ?string, name: string, at: int} */
    private function pending(Request $request): ?array
    {
        $p = $request->session()->get('tg_pending');

        return is_array($p) && time() - (int) ($p['at'] ?? 0) <= self::PENDING_TTL && ! Auth::check() ? $p : null;
    }

    // ---- Bale (bot flow) ---------------------------------------------------------------------------------------------

    public function baleStart(Request $request): RedirectResponse
    {
        abort_unless(Providers::enabled(Providers::BALE), 404);
        $s = $request->session();
        $old = (array) $s->get('bale', []);
        if (isset($old['nonce'])) {
            $this->requests->cancel($old['nonce'], (string) $s->get('msgr_browser', ''));   // a retry replaces the previous request
        }
        if (! $s->has('msgr_browser')) {
            $s->put('msgr_browser', Str::random(40));
        }
        $made = $this->requests->create(Providers::BALE, (string) $s->get('msgr_browser'), Auth::check() ? 'link' : 'login', Auth::user(), app()->getLocale(), $this->clientLabel($request));
        $s->put('bale', ['nonce' => $made['nonce']]);

        return redirect('/auth/bale');
    }

    public function baleWait(Request $request): View|RedirectResponse
    {
        abort_unless(Providers::enabled(Providers::BALE), 404);
        $row = $this->current($request);
        if ($row === null || $this->requests->status($row)['status'] === 'expired') {
            return redirect(Auth::check() ? '/account' : '/login')->withErrors(['messenger' => __('hub.messenger.expired')]);
        }

        return view('auth.messenger-wait', [
            'provider' => Providers::BALE, 'link' => Providers::baleLink((string) $request->session()->get('bale.nonce')),
            'expiresIn' => max(1, (int) now()->diffInSeconds($row->expires_at, false)), 'linking' => Auth::check(),
        ]);
    }

    /** Polled by the page every couple of seconds. Reveals nothing but the state of this browser's own request. */
    public function baleStatus(Request $request): JsonResponse
    {
        $row = $this->current($request);

        return response()->json($row === null ? ['status' => 'expired'] : $this->requests->status($row))->header('Cache-Control', 'no-store');
    }

    public function baleComplete(Request $request): RedirectResponse
    {
        abort_unless(Providers::enabled(Providers::BALE), 404);
        $nonce = (string) $request->session()->get('bale.nonce', '');
        $row = $nonce === '' ? null : $this->requests->consume($nonce, (string) $request->session()->get('msgr_browser', ''));
        if ($row === null) {
            return redirect(Auth::check() ? '/account' : '/login')->withErrors(['messenger' => __('hub.messenger.expired')]);
        }
        $request->session()->forget('bale');
        if ($row->mode === 'link') {
            if (Auth::id() !== (int) $row->link_user_id) {
                return redirect('/login');
            }

            return redirect('/account')->with('messenger_status', __('hub.messenger.linked', ['name' => Providers::label(Providers::BALE)]));
        }
        $user = User::query()->find($row->user_id);

        return $this->completeLogin($request, $user === null ? ['error' => 'failed'] : ['outcome' => IdentityResolver::KNOWN, 'user' => $user], Providers::BALE);
    }

    public function baleCancel(Request $request): RedirectResponse
    {
        $nonce = (string) $request->session()->pull('bale.nonce', '');
        if ($nonce !== '') {
            $this->requests->cancel($nonce, (string) $request->session()->get('msgr_browser', ''));
        }

        return redirect(Auth::check() ? '/account' : '/login');
    }

    private function current(Request $request): ?object
    {
        $nonce = (string) $request->session()->get('bale.nonce', '');

        return $nonce === '' ? null : $this->requests->forBrowser($nonce, (string) $request->session()->get('msgr_browser', ''));
    }

    // ---- Account page --------------------------------------------------------------------------------------------------

    public function unlink(Request $request, string $provider): RedirectResponse
    {
        abort_unless(in_array($provider, Providers::ALL, true), 404);
        $name = Providers::label($provider);
        $result = DB::transaction(function () use ($request, $provider): ?string {
            $user = User::query()->lockForUpdate()->findOrFail($request->user()->id);   // two concurrent unlinks cannot both pass the check
            $mine = DB::table('user_identities')->where('user_id', $user->id)->pluck('provider')->all();
            if (! in_array($provider, $mine, true)) {
                return 'none';
            }
            if (self::signInMethods($user, count($mine)) <= 1) {
                return 'last';
            }
            DB::table('user_identities')->where('user_id', $user->id)->where('provider', $provider)->delete();
            Audit::log($user, 'user.identity_unlinked', 'user', $user->id, ['provider' => $provider], null);

            return null;
        });
        if ($result === 'last') {
            return back()->withErrors(['messenger' => __('hub.messenger.last_method')]);
        }

        return back()->with('messenger_status', __('hub.messenger.unlinked', ['name' => $name]));
    }

    /** Ways to sign in: messenger identities, Google, and a password (only when it is not Google's random placeholder). */
    public static function signInMethods(User $user, int $identities): int
    {
        return $identities + ($user->google_id !== null ? 1 : 0) + ($user->google_id === null && $user->password !== null && $user->email !== null ? 1 : 0);
    }

    // ---- shared ------------------------------------------------------------------------------------------------------------

    /** @param array{outcome: string, user: User}|array{error: string} $r */
    private function completeLogin(Request $request, array $r, string $provider): RedirectResponse
    {
        if (isset($r['error'])) {
            return $this->fail(false, $provider, 'err_'.$r['error']);
        }
        $user = $r['user'];
        if ($user->isBanned()) {
            return $this->fail(false, $provider, 'err_banned');
        }
        Auth::login($user);
        $request->session()->regenerate();

        return redirect()->intended($user->isModerator() ? '/admin' : '/account');
    }

    private function fail(bool $linking, string $provider, string $key): RedirectResponse
    {
        $known = ['err_phone_required', 'err_provider_taken', 'err_signup_closed', 'err_banned', 'err_identity_taken', 'err_phone_taken', 'err_denied', 'err_unavailable'];
        $msg = __('hub.messenger.'.(in_array($key, $known, true) ? $key : 'err_failed'), ['name' => Providers::label($provider)]);

        return redirect($linking ? '/account' : '/login')->withErrors(['messenger' => $msg]);
    }

    /** @param array{outcome: string, user: User}|array{error: string} $r */
    private function linkResult(array $r, string $provider): RedirectResponse
    {
        if (isset($r['error'])) {
            return $this->fail(true, $provider, 'err_'.$r['error']);
        }

        return redirect('/account')->with('messenger_status', __('hub.messenger.linked', ['name' => Providers::label($provider)]));
    }

    /** "Chrome on Windows, IP 203.0.x.x": shown in the bot so the person can tell whether it is their own browser. */
    private function clientLabel(Request $request): string
    {
        $ua = (string) $request->userAgent();
        $browser = match (true) {
            str_contains($ua, 'Edg/') => 'Edge', str_contains($ua, 'OPR/') => 'Opera', str_contains($ua, 'Firefox/') => 'Firefox',
            str_contains($ua, 'Chrome/') => 'Chrome', str_contains($ua, 'Safari/') => 'Safari', default => 'Browser',
        };
        $os = match (true) {
            str_contains($ua, 'Windows') => 'Windows', str_contains($ua, 'Android') => 'Android', str_contains($ua, 'iPhone') || str_contains($ua, 'iPad') => 'iOS',
            str_contains($ua, 'Mac OS') => 'macOS', str_contains($ua, 'Linux') => 'Linux', default => '?',
        };
        $ip = (string) $request->ip();
        $masked = str_contains($ip, ':') ? implode(':', array_slice(explode(':', $ip), 0, 2)).':x' : (implode('.', array_slice(explode('.', $ip), 0, 2)).'.x.x');

        return $browser.' / '.$os.' / IP '.$masked;
    }
}
