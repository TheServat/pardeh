<?php

namespace App\Domain\Account;

use App\Models\User;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

/** Ends every way a person is signed in: app tokens, remember-me and (database driver) browser sessions. */
final class Credentials
{
    /** Revokes all app tokens, rotates the remember token and deletes browser sessions except `$keepSessionId`. */
    public static function revokeAll(User $user, ?string $keepSessionId = null): void
    {
        $user->tokens()->delete();
        $user->forceFill(['remember_token' => Str::random(60)])->save();
        if (config('session.driver') === 'database') {
            $q = DB::table(config('session.table', 'sessions'))->where('user_id', $user->id);
            if ($keepSessionId !== null) {
                $q->where('id', '!=', $keepSessionId);
            }
            $q->delete();
        }
    }
}
