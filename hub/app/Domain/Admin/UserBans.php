<?php

namespace App\Domain\Admin;

use App\Domain\Site\Audit;
use App\Models\User;
use Illuminate\Support\Facades\DB;

/** Ban or unban an account (a ban signs every app and browser out at once). Shared by the users page and the review queue. */
final class UserBans
{
    public static function set(User $actor, int $userId, bool $ban, ?string $note = null): void
    {
        $target = User::query()->findOrFail($userId);
        abort_if($target->isAdmin(), 403, 'Administrators cannot be banned here.');
        abort_if($target->id === $actor->id, 403);
        $target->forceFill(['banned_at' => $ban ? now() : null])->save();
        if ($ban) {
            $target->tokens()->delete();
            DB::table('sessions')->where('user_id', $target->id)->delete();
        }
        Audit::log($actor, $ban ? 'user.ban' : 'user.unban', 'user', $target->id, null, null, $note);
    }
}
