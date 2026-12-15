<?php

namespace App\Social;

use App\Jobs\ScanContent;
use App\Models\User;
use Illuminate\Support\Facades\DB;

/** The public profile extras kept by the social module: a short bio. The name (and later the username) lives in `users`. */
final class Profiles
{
    public const BIO_MAX = 300;

    /** Member id for a profile reference: the numeric id, or a username (case, dots, underscores and lookalikes ignored). Null when unknown. */
    public static function resolve(string $ref): ?int
    {
        if (ctype_digit($ref)) {
            return (int) $ref;
        }
        $id = DB::table('users')->where('username_key', \App\Domain\Profile\Username::key($ref))->value('id');

        return $id === null ? null : (int) $id;
    }

    public static function bio(int $userId): ?string
    {
        return DB::table('social_profiles')->where('user_id', $userId)->value('bio');
    }

    public static function saveBio(User $user, string $bio): void
    {
        $bio = trim((string) preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F]/u', '', $bio));
        if (mb_strlen($bio) > self::BIO_MAX) {
            throw new SocialException('bad_bio');
        }
        DB::table('social_profiles')->upsert([['user_id' => $user->id, 'bio' => $bio === '' ? null : $bio, 'updated_at' => now()]], ['user_id'], ['bio', 'updated_at']);
        ScanContent::for('profile', $user->id);   // a bio is public text
    }
}
