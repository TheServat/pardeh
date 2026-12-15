<?php

namespace App\Http\Controllers\Web;

use App\Domain\Account\Credentials;
use App\Domain\Captcha\CaptchaVerifier;
use App\Domain\Site\Audit;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use App\Models\User;
use Illuminate\Auth\Events\PasswordReset;
use Illuminate\Auth\Events\Registered;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Foundation\Auth\EmailVerificationRequest;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Str;
use Illuminate\Validation\Rules\Password as PasswordRule;
use Illuminate\View\View;
use Laravel\Socialite\Facades\Socialite;
use Throwable;

/** Email + password sign-in with verification and reset, plus Google. Every attempt path is rate limited. */
class AuthController extends Controller
{
    private const ACCOUNT_FAILURES = 15;

    private const ACCOUNT_WINDOW = 900;

    public function showLogin(): View
    {
        return view('auth.login', ['google' => $this->googleReady(), 'signup' => (bool) Settings::get('signup.enabled')]);
    }

    public function login(Request $request, CaptchaVerifier $captcha): RedirectResponse
    {
        $data = $request->validate(['email' => ['required', 'email', 'max:190'], 'password' => ['required', 'string', 'max:200']]);
        $key = 'login:'.Str::lower($data['email']).'|'.$request->ip();
        $ipKey = 'login-ip:'.$request->ip();
        // Per account across all addresses, so a botnet cannot guess one password from many IPs. Trade-off: someone can
        // slow a known address down; the owner still has password reset, and the window is short.
        $acctKey = 'login-acct:'.hash('sha256', Str::lower($data['email']));
        if (RateLimiter::tooManyAttempts($key, 5) || RateLimiter::tooManyAttempts($ipKey, 30) || RateLimiter::tooManyAttempts($acctKey, self::ACCOUNT_FAILURES)) {
            return back()->withInput($request->only('email'))->withErrors(['email' => __('hub.throttle', ['seconds' => max(RateLimiter::availableIn($key), RateLimiter::availableIn($ipKey), RateLimiter::availableIn($acctKey))])]);
        }
        // Risk based captcha: required only after repeated failures from this address, and only when the admin switched it on.
        if (Settings::get('captcha.login') && RateLimiter::attempts($ipKey) >= 3 && ! $captcha->verify((string) $request->input('kelid_token', ''), 'login', $request->ip())) {
            return back()->withInput($request->only('email'))->withErrors(['captcha' => __('hub.captcha_failed')]);
        }
        $user = User::where('email', $data['email'])->first();
        // Same work and same answer whether or not the address exists, so the form does not reveal accounts.
        if ($user === null) {
            Hash::make($data['password']);   // spend the same time as a real check
        }
        $ok = $user !== null && Hash::check($data['password'], (string) $user->password);
        if (! $ok || $user === null) {
            RateLimiter::hit($key, 300);
            RateLimiter::hit($ipKey, 300);
            RateLimiter::hit($acctKey, self::ACCOUNT_WINDOW);

            return back()->withInput($request->only('email'))->withErrors(['email' => __('hub.bad_credentials')]);
        }
        if ($user->isBanned()) {
            return back()->withErrors(['email' => __('hub.suspended')]);
        }
        RateLimiter::clear($key);
        RateLimiter::clear($acctKey);
        Auth::login($user, $request->boolean('remember'));
        $request->session()->regenerate();

        return redirect()->intended($user->isModerator() ? '/admin' : '/account');
    }

    public function logout(Request $request): RedirectResponse
    {
        Auth::logout();
        $request->session()->invalidate();
        $request->session()->regenerateToken();

        return redirect('/');
    }

    public function showRegister(): View
    {
        abort_unless(Settings::get('signup.enabled'), 403, __('hub.signup_closed'));

        return view('auth.register', ['google' => $this->googleReady()]);
    }

    public function register(Request $request): RedirectResponse
    {
        abort_unless(Settings::get('signup.enabled'), 403, __('hub.signup_closed'));
        $data = $request->validate([
            'name' => ['required', 'string', 'max:80'], 'email' => ['required', 'email', 'max:190', 'unique:users,email'],
            'password' => ['required', 'confirmed', PasswordRule::min(10)],
        ]);
        $user = User::create($data);
        event(new Registered($user));
        Auth::login($user);
        $request->session()->regenerate();

        return redirect()->route('verification.notice');
    }

    public function verifyNotice(): View
    {
        return view('auth.verify');
    }

    public function verify(EmailVerificationRequest $request): RedirectResponse
    {
        $request->fulfill();

        return redirect('/account')->with('status', 'verified');
    }

    public function resend(Request $request): RedirectResponse
    {
        $request->user()->sendEmailVerificationNotification();

        return back()->with('status', 'verification-link-sent');
    }

    public function showForgot(): View
    {
        return view('auth.forgot');
    }

    public function sendReset(Request $request): RedirectResponse
    {
        $data = $request->validate(['email' => ['required', 'email']]);
        Password::sendResetLink($data);

        // The same answer for known and unknown addresses.
        return back()->with('status', 'reset_sent');
    }

    public function showReset(Request $request, string $token): View
    {
        return view('auth.reset', ['token' => $token, 'email' => (string) $request->query('email', '')]);
    }

    public function reset(Request $request): RedirectResponse
    {
        $data = $request->validate(['token' => ['required'], 'email' => ['required', 'email'], 'password' => ['required', 'confirmed', PasswordRule::min(10)]]);
        $status = Password::reset($data, function (User $user, string $password): void {
            $user->forceFill(['password' => $password])->save();
            Credentials::revokeAll($user);   // a reset signs out every app and every other browser session
            event(new PasswordReset($user));
        });

        return $status === Password::PASSWORD_RESET ? redirect('/login')->with('status', 'password_reset') : back()->withErrors(['email' => __($status)]);
    }

    public function google(): \Symfony\Component\HttpFoundation\RedirectResponse
    {
        abort_unless($this->googleReady(), 404);

        return Socialite::driver('google')->redirect();
    }

    public function googleCallback(Request $request): RedirectResponse
    {
        abort_unless($this->googleReady(), 404);
        try {
            $g = Socialite::driver('google')->user();
        } catch (Throwable) {
            return redirect('/login')->withErrors(['email' => __('hub.bad_credentials')]);
        }
        $sub = (string) $g->getId();
        $email = Str::lower(trim((string) $g->getEmail()));
        $raw = is_array($g->user ?? null) ? $g->user : [];
        $verified = filter_var($raw['email_verified'] ?? $raw['verified_email'] ?? false, FILTER_VALIDATE_BOOLEAN);
        $user = $sub === '' ? null : User::where('google_id', $sub)->first();
        if ($user === null) {
            // An unverified Google email proves nothing about who owns it: never create or link by it.
            if ($sub === '' || $email === '' || ! $verified) {
                return redirect('/login')->withErrors(['email' => __('hub.google_unverified')]);
            }
            $user = $this->linkOrCreateGoogleUser($sub, $email, (string) ($g->getName() ?: $email));
            if ($user === null) {
                return redirect('/login')->withErrors(['email' => __('hub.google_mismatch')]);
            }
        }
        abort_if($user->isBanned(), 403, __('hub.suspended'));
        Auth::login($user);
        $request->session()->regenerate();

        return redirect()->intended('/account');
    }

    /**
     * Google vouches for `$email` (email_verified is true). Policy for an existing local account with that email:
     * - already verified locally: link it (its owner proved the address, so did Google);
     * - never verified (for example a password sign-up by somebody else, the pre-hijack case): Google's proof makes the
     *   Google user the owner, so in one transaction the account is taken over: random unusable password, every app
     *   token and other session revoked, address marked verified, audited. A password set earlier by an attacker is dead.
     * - linked to a different Google account: refused (null).
     */
    private function linkOrCreateGoogleUser(string $sub, string $email, string $name): ?User
    {
        try {
            return DB::transaction(function () use ($sub, $email, $name): ?User {
                $user = User::whereRaw('lower(email) = ?', [$email])->lockForUpdate()->first();
                if ($user === null) {
                    abort_unless(Settings::get('signup.enabled'), 403, __('hub.signup_closed'));
                    $user = User::create(['name' => $name, 'email' => $email, 'password' => Str::random(40), 'google_id' => $sub]);
                    $user->forceFill(['email_verified_at' => now()])->save();

                    return $user;
                }
                if ($user->google_id !== null) {
                    return $user->google_id === $sub ? $user : null;
                }
                if ($user->email_verified_at !== null) {
                    $user->forceFill(['google_id' => $sub])->save();

                    return $user;
                }
                $user->forceFill(['password' => Str::random(40), 'google_id' => $sub, 'email_verified_at' => now()])->save();
                Credentials::revokeAll($user);
                Audit::log($user, 'user.google_takeover', 'user', $user->id, null, ['email_verified' => true], 'Unverified local account taken over by the verified Google owner; password reset, sessions and tokens revoked.');

                return $user;
            });
        } catch (UniqueConstraintViolationException) {
            return User::where('google_id', $sub)->first();   // a concurrent callback for the same Google account won the race
        }
    }

    private function googleReady(): bool
    {
        return (bool) Settings::get('google.enabled') && config('services.google.client_id') && config('services.google.client_secret');
    }
}
