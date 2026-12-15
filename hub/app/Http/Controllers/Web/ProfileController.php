<?php

namespace App\Http\Controllers\Web;

use App\Domain\Profile\AvatarPresets;
use App\Domain\Profile\AvatarService;
use App\Domain\Profile\UsernameService;
use App\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Storage;
use Illuminate\View\View;
use Symfony\Component\HttpFoundation\Response;

/** The profile step: choose a username (required after sign-in) and an avatar. Also reachable later from the account page. */
class ProfileController extends Controller
{
    public function show(Request $request): View
    {
        return view('account.profile', ['u' => $request->user(), 'presets' => AvatarPresets::ids(), 'colors' => AvatarPresets::COLORS, 'first' => $request->user()->username === null]);
    }

    /** Live availability check. Answers about usernames only; it never says anything about emails or phone numbers. */
    public function check(Request $request, UsernameService $names): JsonResponse
    {
        $name = trim((string) $request->query('name', ''));
        $problem = $names->problem($name, $request->user());

        return response()->json(['available' => $problem === null, 'reason' => $problem])->header('Cache-Control', 'no-store');
    }

    public function setUsername(Request $request, UsernameService $names): RedirectResponse
    {
        $d = $request->validate(['username' => ['required', 'string', 'max:40']]);
        $first = $request->user()->username === null;
        $problem = $names->set($request->user(), $d['username']);
        if ($problem !== null) {
            return back()->withInput()->withErrors(['username' => __('hub.profile.err_'.$problem)]);
        }

        return $first ? redirect()->intended('/account') : back()->with('profile_status', __('hub.profile.saved'));
    }

    public function setPreset(Request $request, AvatarService $avatars): RedirectResponse
    {
        $d = $request->validate(['preset' => ['required', 'string', 'max:4'], 'bg' => ['required', 'string', 'max:7']]);
        $err = $avatars->setPreset($request->user(), $d['preset'], $d['bg']);

        return $err === null ? back()->with('profile_status', __('hub.profile.saved')) : back()->withErrors(['avatar' => __('hub.profile.err_avatar')]);
    }

    public function upload(Request $request, AvatarService $avatars): RedirectResponse
    {
        $request->validate(['image' => ['required', 'file', 'max:2048']], ['image.max' => __('hub.profile.err_size')]);
        $err = $avatars->upload($request->user(), $request->file('image'));
        if ($err !== null) {
            return back()->withErrors(['avatar' => __('hub.profile.err_img_'.$err)]);
        }

        return back()->with('profile_status', __($request->user()->avatar_status === 'pending' ? 'hub.profile.pending' : 'hub.profile.saved'));
    }

    public function reset(Request $request, AvatarService $avatars): RedirectResponse
    {
        $avatars->reset($request->user());

        return back()->with('profile_status', __('hub.profile.saved'));
    }

    /** The uploader's own pending image (everybody else sees initials until it is approved). */
    public function preview(Request $request): Response
    {
        $path = AvatarService::path($request->user());
        abort_if($path === null || ! Storage::disk(AvatarService::DISK)->exists($path), 404);

        return response(Storage::disk(AvatarService::DISK)->get($path), 200, ['Content-Type' => 'image/webp', 'Cache-Control' => 'private, no-store', 'X-Content-Type-Options' => 'nosniff']);
    }
}
