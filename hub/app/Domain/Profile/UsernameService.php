<?php

namespace App\Domain\Profile;

use App\Domain\Site\Audit;
use App\Models\User;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Support\Facades\DB;

/**
 * Choosing and changing usernames. Uniqueness is the unique index on `username_key` (case-insensitive and lookalike-proof),
 * so two people picking the same name at the same moment cannot both win: the loser's insert violates the index and gets
 * "taken". A name given up is reserved for its old owner for 30 days; a change is allowed once per 30 days and audited.
 */
class UsernameService
{
    public const INVALID = 'invalid';

    public const RESERVED = 'reserved';

    public const BLOCKED = 'blocked';

    public const TAKEN = 'taken';

    public const COOLDOWN = 'cooldown';

    public function __construct(private readonly TermScreen $terms) {}

    /** @return ?string null when the name can be used by `$user`, else the reason code */
    public function problem(string $name, ?User $user): ?string
    {
        if (! Username::valid($name)) {
            return self::INVALID;
        }
        if (Username::reserved($name)) {
            return self::RESERVED;
        }
        $key = Username::key($name);
        $own = $user !== null && $user->username_key === $key;
        if (! $own && $this->terms->blocks($name)) {
            return self::BLOCKED;
        }
        if (! $own && $this->taken($key, $user?->id)) {
            return self::TAKEN;
        }
        if (! $own && $user?->username !== null && $user->username_changed_at !== null
            && $user->username_changed_at->gt(now()->subDays((int) config('hub.profile.username_cooldown_days', 30)))) {
            return self::COOLDOWN;
        }

        return null;
    }

    /** @return ?string null on success, else the reason code */
    public function set(User $user, string $name): ?string
    {
        $name = trim($name);
        try {
            return DB::transaction(function () use ($user, $name): ?string {
                $u = User::query()->lockForUpdate()->findOrFail($user->id);   // a double submit or two tabs run one after the other
                $problem = $this->problem($name, $u);
                if ($problem !== null) {
                    return $problem;
                }
                $oldKey = $u->username_key;
                $old = $u->username;
                $newKey = Username::key($name);
                $changed = $oldKey !== null && $oldKey !== $newKey;
                if ($changed) {
                    DB::table('username_reservations')->updateOrInsert(['username_key' => $oldKey], ['user_id' => $u->id, 'until' => now()->addDays((int) config('hub.profile.username_cooldown_days', 30))]);
                }
                $u->forceFill(['username' => $name, 'username_changed_at' => $changed ? now() : $u->username_changed_at, 'avatar_version' => $u->avatar_version + 1])->save();
                Audit::log($u, $old === null ? 'user.username_set' : 'user.username_changed', 'user', $u->id, $old === null ? null : ['username' => $old], ['username' => $name]);
                $user->setRawAttributes($u->getAttributes(), true);

                return null;
            });
        } catch (UniqueConstraintViolationException) {
            return self::TAKEN;   // the other request won the race for the same key
        }
    }

    /** Hourly sweep of expired reservations. */
    public static function prune(): void
    {
        DB::table('username_reservations')->where('until', '<', now())->delete();
    }

    private function taken(string $key, ?int $by): bool
    {
        if (User::query()->where('username_key', $key)->when($by !== null, fn ($q) => $q->where('id', '!=', $by))->exists()) {
            return true;
        }

        return DB::table('username_reservations')->where('username_key', $key)->where('until', '>', now())->when($by !== null, fn ($q) => $q->where('user_id', '!=', $by))->exists();
    }
}
