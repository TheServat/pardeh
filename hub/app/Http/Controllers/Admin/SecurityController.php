<?php

namespace App\Http\Controllers\Admin;

use App\Domain\Site\Audit;
use App\Domain\Site\Totp;
use App\Http\Controllers\Controller;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\View\View;

/** Two-step verification (TOTP) for admins and the "type your password again" gate for sensitive actions. */
class SecurityController extends Controller
{
    public function setup(Request $request): View
    {
        $user = $request->user();
        abort_if($user->totp_confirmed_at !== null, 404);
        $secret = $request->session()->get('totp_pending') ?? Totp::generateSecret();
        $request->session()->put('totp_pending', $secret);

        return view('admin.2fa', ['mode' => 'setup', 'secret' => $secret, 'uri' => Totp::uri($secret, $user->email ?? $user->name, (string) config('app.name', 'Pisheyar'))]);
    }

    public function confirmSetup(Request $request): RedirectResponse
    {
        $user = $request->user();
        abort_if($user->totp_confirmed_at !== null, 404);
        $secret = (string) $request->session()->get('totp_pending');
        $code = (string) $request->validate(['code' => ['required', 'digits:6']])['code'];
        if ($secret === '' || ! $this->accept($user->id, $secret, $code)) {
            return back()->withErrors(['code' => __('hub.2fa_bad')]);
        }
        $user->forceFill(['totp_secret' => Crypt::encryptString($secret), 'totp_confirmed_at' => now()])->save();
        $request->session()->forget('totp_pending');
        $request->session()->put(['admin_2fa' => true, 'admin_confirmed_at' => time()]);
        Audit::log($user, 'admin.2fa.enabled', 'user', $user->id);

        return redirect()->route('admin.dashboard');
    }

    public function challenge(Request $request): View
    {
        abort_if($request->user()->totp_confirmed_at === null, 404);

        return view('admin.2fa', ['mode' => 'challenge']);
    }

    public function verify(Request $request): RedirectResponse
    {
        $user = $request->user();
        $code = (string) $request->validate(['code' => ['required', 'digits:6']])['code'];
        $key = '2fa:'.$user->id;
        if (RateLimiter::tooManyAttempts($key, 5)) {
            return back()->withErrors(['code' => __('hub.throttle', ['seconds' => RateLimiter::availableIn($key)])]);
        }
        $secret = $user->totp_secret === null ? '' : Crypt::decryptString($user->totp_secret);
        if ($secret === '' || ! $this->accept($user->id, $secret, $code)) {
            RateLimiter::hit($key, 300);

            return back()->withErrors(['code' => __('hub.2fa_bad')]);
        }
        RateLimiter::clear($key);
        $request->session()->regenerate();
        $request->session()->put(['admin_2fa' => true, 'admin_confirmed_at' => time()]);

        return redirect()->intended(route('admin.dashboard'));
    }

    public function confirmForm(): View
    {
        return view('admin.confirm');
    }

    public function confirm(Request $request): RedirectResponse
    {
        $d = $request->validate(['password' => ['required', 'string']]);
        $key = 'confirm:'.$request->user()->id;
        if (RateLimiter::tooManyAttempts($key, 5) || ! Hash::check($d['password'], (string) $request->user()->password)) {
            RateLimiter::hit($key, 300);

            return back()->withErrors(['password' => __('hub.bad_credentials')]);
        }
        RateLimiter::clear($key);
        $request->session()->put('admin_confirmed_at', time());

        return redirect()->intended(route('admin.dashboard'));
    }

    /** A code is accepted once: replaying a just-used code (shoulder surfing, proxies) is refused. */
    private function accept(int $userId, string $secret, string $code): bool
    {
        return Totp::verify($secret, $code) && Cache::add("totp:$userId:$code", 1, 120);
    }
}
