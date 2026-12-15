<?php

namespace App\Http\Controllers\Api;

use App\Domain\Account\AccountService;
use App\Domain\Identity\DeviceLogin;
use App\Domain\Profile\AvatarService;
use App\Domain\Profile\UsernameService;
use App\Http\Controllers\Controller;
use App\Models\Device;
use App\Support\Problem;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\StreamedResponse;

class MeController extends Controller
{
    public function show(Request $request): JsonResponse
    {
        $u = $request->user();

        return response()->json(['id' => $u->id, 'name' => $u->name, 'username' => $u->username, 'avatar_url' => AvatarService::url($u), 'email' => $u->email, 'role' => $u->role, 'reputation' => $u->reputation]);
    }

    /** Sets or changes the username (an app whose token predates usernames can fix it without a browser). */
    public function username(Request $request, UsernameService $names): JsonResponse
    {
        $d = $request->validate(['username' => ['required', 'string', 'max:40']]);
        $problem = $names->set($request->user(), $d['username']);
        if ($problem !== null) {
            return Problem::make(422, 'Username not available', null, ['error' => 'username_'.$problem, 'errors' => ['username' => [$problem]]]);
        }

        return $this->show($request);
    }

    public function devices(Request $request): JsonResponse
    {
        $currentToken = $request->user()->currentAccessToken()->id ?? null;
        $devices = Device::query()->where('user_id', $request->user()->id)->whereNull('revoked_at')->orderByDesc('id')->get();

        return response()->json(['devices' => $devices->map(fn (Device $d) => [
            'id' => $d->id, 'name' => $d->name, 'platform' => $d->platform, 'last_sync_at' => $d->last_sync_at?->toIso8601String(),
            'created_at' => $d->created_at?->toIso8601String(), 'current' => $d->token_id === $currentToken,
        ])->all()]);
    }

    public function revoke(Request $request, int $device, DeviceLogin $login): JsonResponse
    {
        abort_unless($login->revoke($request->user(), $device), 404);

        return response()->json(null, 204);
    }

    /** Signs this device out (revokes the token in use). */
    public function logout(Request $request, DeviceLogin $login): JsonResponse
    {
        $tokenId = $request->user()->currentAccessToken()->id ?? null;
        $device = Device::query()->where('user_id', $request->user()->id)->where('token_id', $tokenId)->first();
        if ($device !== null) {
            $login->revoke($request->user(), $device->id);
        } else {
            $request->user()->currentAccessToken()->delete();
        }

        return response()->json(null, 204);
    }

    /** GDPR-style export: everything the Hub holds about the user, streamed as a JSON download. */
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

    /** Deletes the account. `mode` chooses what happens to public contributions: anonymise or delete. */
    public function destroy(Request $request, AccountService $accounts): JsonResponse
    {
        $d = $request->validate(['mode' => ['required', 'in:anonymise,delete'], 'confirm' => ['required', 'in:DELETE']]);
        abort_if($request->user()->isAdmin(), 403, 'Admins cannot delete their account here.');
        $accounts->delete($request->user(), $d['mode']);

        return response()->json(null, 204);
    }
}
