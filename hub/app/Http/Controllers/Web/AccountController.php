<?php

namespace App\Http\Controllers\Web;

use App\Domain\Account\AccountService;
use App\Domain\Identity\DeviceLogin;
use App\Domain\Messenger\Providers;
use App\Http\Controllers\Controller;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\View\View;
use Symfony\Component\HttpFoundation\StreamedResponse;

class AccountController extends Controller
{
    public function show(Request $request): View
    {
        $devices = DB::table('devices')->where('user_id', $request->user()->id)->whereNull('revoked_at')->orderByDesc('id')->get();

        $linked = DB::table('user_identities')->where('user_id', $request->user()->id)->pluck('provider')->all();
        // A messenger shows up when it is configured, or when it is already linked (so it can still be unlinked).
        $messengers = array_values(array_unique(array_merge(Providers::active(), $linked)));

        return view('account.show', ['devices' => $devices, 'linked' => $linked, 'messengers' => $messengers]);
    }

    public function revoke(Request $request, DeviceLogin $login, int $device): RedirectResponse
    {
        $login->revoke($request->user(), $device);

        return back()->with('status', 'revoked');
    }

    public function export(Request $request, AccountService $accounts): StreamedResponse
    {
        $user = $request->user();

        return response()->streamDownload(function () use ($accounts, $user): void {
            $accounts->export($user, function (string $chunk): void {
                echo $chunk;
                flush();
            });
        }, 'oly-export-'.now()->format('Ymd').'.json', ['Content-Type' => 'application/json', 'Cache-Control' => 'private, no-store']);
    }

    /** Deleting needs the current password again, so a hijacked session alone cannot wipe an account. */
    public function destroy(Request $request, AccountService $accounts): RedirectResponse
    {
        $user = $request->user();
        $d = $request->validate(['mode' => ['required', 'in:anonymise,delete']] + ($user->password === null ? ['confirm_word' => ['required', 'string']] : ['password' => ['required', 'string']]));
        abort_if($user->isAdmin(), 403, 'Admins cannot delete their account here.');
        // A messenger-only account has no password: it types the confirmation word instead.
        $ok = $user->password === null ? hash_equals('DELETE', trim($d['confirm_word'])) : Hash::check($d['password'], (string) $user->password);
        if (! $ok) {
            return back()->withErrors(['password' => __('hub.bad_credentials')]);
        }
        // Sign out first: logging out rotates the remember token with save(), which would re-insert a row that was already deleted.
        Auth::logout();
        $request->session()->invalidate();
        $accounts->delete($user, $d['mode']);

        return redirect('/');
    }
}
