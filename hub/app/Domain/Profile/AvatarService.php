<?php

namespace App\Domain\Profile;

use App\Domain\Site\Audit;
use App\Models\User;
use Illuminate\Http\UploadedFile;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;

/**
 * Avatars: a built-in preset with a background colour, an uploaded image, or generated initials (the default).
 *
 * Uploads are never stored as received. The bytes are identified by content (not extension or client MIME type), refused when
 * animated or when the decoded size could exhaust memory (decompression bomb), then decoded, rotated by EXIF, cropped to a
 * square and re-encoded as a 256x256 WebP, which drops every piece of metadata. The file gets a random name. An ImageScreen
 * decides whether it is approved, pending (visible to the uploader only) or rejected.
 */
class AvatarService
{
    public const SIZE = 256;

    public const DISK = 'local';

    public function __construct(private readonly ImageScreen $screen) {}

    public static function url(User $user): string
    {
        return url('/avatars/'.$user->id).'?v='.$user->avatar_version;
    }

    public static function presetUrl(string $id, string $bg): string
    {
        return url('/avatars/preset/'.$id).'?bg='.rawurlencode($bg);
    }

    /** @return ?string null on success, or: preset | color */
    public function setPreset(User $user, string $preset, string $bg): ?string
    {
        if (! AvatarPresets::valid($preset)) {
            return 'preset';
        }
        if (! AvatarPresets::validColor($bg)) {
            return 'color';
        }
        $this->replace($user, ['avatar_kind' => 'preset', 'avatar_preset' => $preset, 'avatar_bg' => strtolower($bg), 'avatar_file' => null, 'avatar_status' => null]);

        return null;
    }

    public function reset(User $user): void
    {
        $this->replace($user, ['avatar_kind' => null, 'avatar_preset' => null, 'avatar_bg' => null, 'avatar_file' => null, 'avatar_status' => null]);
    }

    /** @return ?string null on success, or: size | type | animated | dimensions | invalid | rejected */
    public function upload(User $user, UploadedFile $file): ?string
    {
        $max = (int) config('hub.profile.avatar_max_bytes');
        if (! $file->isValid() || $file->getSize() === false || $file->getSize() > $max || $file->getSize() < 16) {
            return 'size';
        }
        $bytes = (string) file_get_contents($file->getRealPath(), false, null, 0, $max + 1);
        $webp = $this->reencode($bytes, $error);
        if ($webp === null) {
            return $error;
        }
        $verdict = $this->screen->review($webp);
        if ($verdict === ImageScreen::REJECTED) {
            return 'rejected';
        }
        $name = 'avatars/'.bin2hex(random_bytes(16)).'.webp';
        Storage::disk(self::DISK)->put($name, $webp);
        $this->replace($user, ['avatar_kind' => 'upload', 'avatar_preset' => null, 'avatar_bg' => null, 'avatar_file' => substr($name, 8), 'avatar_status' => $verdict]);

        return null;
    }

    /** A moderator decides a pending upload. */
    public function decide(User $user, bool $approve, ?User $by): void
    {
        DB::transaction(function () use ($user, $approve, $by): void {
            $u = User::query()->lockForUpdate()->findOrFail($user->id);
            if ($u->avatar_kind !== 'upload' || $u->avatar_status !== 'pending') {
                return;
            }
            if ($approve) {
                $u->forceFill(['avatar_status' => 'approved', 'avatar_version' => $u->avatar_version + 1])->save();
            } else {
                $this->deleteFile($u->avatar_file);
                $u->forceFill(['avatar_kind' => null, 'avatar_file' => null, 'avatar_status' => 'rejected', 'avatar_version' => $u->avatar_version + 1])->save();
            }
            Audit::log($by, $approve ? 'user.avatar_approved' : 'user.avatar_rejected', 'user', $u->id);
        });
    }

    /** Path on the disk of the user's stored upload, or null. */
    public static function path(User $user): ?string
    {
        return $user->avatar_kind === 'upload' && $user->avatar_file !== null ? 'avatars/'.$user->avatar_file : null;
    }

    /** @param array<string, mixed> $attrs */
    private function replace(User $user, array $attrs): void
    {
        $old = DB::transaction(function () use ($user, $attrs): ?string {
            $u = User::query()->lockForUpdate()->findOrFail($user->id);   // two uploads at once: the last one wins, each removes only what it replaced
            $old = $u->avatar_kind === 'upload' ? $u->avatar_file : null;
            $u->forceFill($attrs + ['avatar_version' => $u->avatar_version + 1])->save();
            $user->setRawAttributes($u->getAttributes(), true);

            return $old;
        });
        if ($old !== null && $old !== ($attrs['avatar_file'] ?? null)) {
            $this->deleteFile($old);
        }
    }

    private function deleteFile(?string $file): void
    {
        if ($file !== null && preg_match('/^[a-f0-9]{32}\.webp$/', $file) === 1) {
            Storage::disk(self::DISK)->delete('avatars/'.$file);
        }
    }

    /**
     * Decodes and re-encodes an image; on failure returns null and sets the reason code.
     *
     * @param-out string $error
     */
    private function reencode(string $bytes, ?string &$error): ?string
    {
        $error = 'invalid';
        $info = @getimagesizefromstring($bytes);
        if ($info === false || ! in_array($info[2], [IMAGETYPE_JPEG, IMAGETYPE_PNG, IMAGETYPE_WEBP], true)) {
            $error = 'type';

            return null;
        }
        $mime = (new \finfo(FILEINFO_MIME_TYPE))->buffer($bytes);
        if (! in_array($mime, ['image/jpeg', 'image/png', 'image/webp'], true)) {
            $error = 'type';

            return null;
        }
        [$w, $h] = $info;
        if ($w < 16 || $h < 16 || $w > 20000 || $h > 20000 || $w * $h > (int) config('hub.profile.avatar_max_pixels')) {
            $error = 'dimensions';   // checked on the header, before any pixel is decoded

            return null;
        }
        if (self::animated($bytes, $info[2])) {
            $error = 'animated';

            return null;
        }
        $src = @imagecreatefromstring($bytes);
        if ($src === false) {
            return null;
        }
        if ($info[2] === IMAGETYPE_JPEG && function_exists('exif_read_data')) {
            $exif = @exif_read_data('data://image/jpeg;base64,'.base64_encode($bytes));
            $rot = match ((int) ($exif['Orientation'] ?? 1)) {
                3 => 180, 6 => -90, 8 => 90, default => 0,
            };
            if ($rot !== 0 && ($r = imagerotate($src, $rot, 0)) !== false) {
                $src = $r;
            }
        }
        $sw = imagesx($src);
        $sh = imagesy($src);
        $side = min($sw, $sh);
        $dst = imagecreatetruecolor(self::SIZE, self::SIZE);
        imagealphablending($dst, false);
        imagesavealpha($dst, true);
        imagefill($dst, 0, 0, (int) imagecolorallocatealpha($dst, 0, 0, 0, 127));
        imagecopyresampled($dst, $src, 0, 0, intdiv($sw - $side, 2), intdiv($sh - $side, 2), self::SIZE, self::SIZE, $side, $side);
        ob_start();
        $ok = imagewebp($dst, null, 82);
        $out = (string) ob_get_clean();
        if (! $ok || $out === '') {
            return null;
        }

        return $out;
    }

    private static function animated(string $bytes, int $type): bool
    {
        if ($type === IMAGETYPE_PNG) {
            $idat = strpos($bytes, 'IDAT');

            return ($actl = strpos($bytes, 'acTL')) !== false && ($idat === false || $actl < $idat);   // APNG
        }
        if ($type === IMAGETYPE_WEBP) {
            return str_contains(substr($bytes, 0, 4096), 'ANIM') || (strlen($bytes) > 20 && substr($bytes, 12, 4) === 'VP8X' && (ord($bytes[20]) & 0x02) !== 0);
        }

        return false;
    }
}
