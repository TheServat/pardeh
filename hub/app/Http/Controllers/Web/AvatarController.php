<?php

namespace App\Http\Controllers\Web;

use App\Domain\Profile\AvatarPresets;
use App\Domain\Profile\AvatarService;
use App\Http\Controllers\Controller;
use App\Models\User;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Storage;

/**
 * Public avatar images (no session, long cache; the `?v=` in the URL changes whenever the image does). Only an approved
 * upload is served as a photo: pending and rejected ones show the generated initials.
 */
class AvatarController extends Controller
{
    private const CACHE = 'public, max-age=31536000, immutable';

    public function user(int $user): Response
    {
        $u = User::query()->find($user);
        abort_if($u === null, 404);
        if ($u->avatar_kind === 'upload' && $u->avatar_status === 'approved') {
            $path = AvatarService::path($u);
            if ($path !== null && Storage::disk(AvatarService::DISK)->exists($path)) {
                return response(Storage::disk(AvatarService::DISK)->get($path), 200, $this->headers('image/webp'));
            }
        }
        if ($u->avatar_kind === 'preset' && AvatarPresets::valid((string) $u->avatar_preset)) {
            return response(AvatarPresets::svg((string) $u->avatar_preset, (string) $u->avatar_bg), 200, $this->headers('image/svg+xml'));
        }

        return response(AvatarPresets::initials($u->id, $u->username ?? $u->name), 200, $this->headers('image/svg+xml'));
    }

    public function preset(string $id, \Illuminate\Http\Request $request): Response
    {
        abort_unless(AvatarPresets::valid($id), 404);

        return response(AvatarPresets::svg($id, (string) $request->query('bg', '')), 200, $this->headers('image/svg+xml'));
    }

    /** @return array<string, string> */
    private function headers(string $type): array
    {
        return ['Content-Type' => $type, 'Cache-Control' => self::CACHE, 'X-Content-Type-Options' => 'nosniff', 'Content-Security-Policy' => "default-src 'none'; style-src 'unsafe-inline'; sandbox"];
    }
}
