<?php

namespace App\Social;

use Illuminate\Contracts\Database\Query\Expression;
use Illuminate\Support\Facades\DB;

/**
 * The public name of a member is the username (unique, chosen at sign-up); the account name is only a fallback for accounts that
 * have not chosen one yet. Never expose `users.name` directly on a public surface.
 */
final class Name
{
    /** SQL expression for the public name of the user table aliased `$alias`, as column `$as`. */
    public static function select(string $alias = 'u', string $as = 'name'): Expression
    {
        return DB::raw("coalesce($alias.username, $alias.name) as $as");
    }

    public static function of(object $user): string
    {
        return (string) (($user->username ?? '') !== '' ? $user->username : ($user->name ?? ''));
    }

    /** Profile path of a member: by username when there is one, by id otherwise. */
    public static function path(int $id, ?string $username): string
    {
        return '/community/u/'.($username !== null && $username !== '' ? $username : $id);
    }
}
