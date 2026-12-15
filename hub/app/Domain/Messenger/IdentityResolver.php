<?php

namespace App\Domain\Messenger;

use App\Domain\Site\Audit;
use App\Domain\Site\Settings;
use App\Models\User;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Support\Facades\DB;

/**
 * Decides which account a verified messenger identity signs into, so one person does not end up with two accounts.
 *
 *   1. the (provider, provider user id) is already linked: that account;
 *   2. otherwise the verified phone number is already on an account: link the identity to it (never a second account);
 *   3. otherwise create an account (signup must be open). A phone number is required for steps 2 and 3.
 *
 * Residual risk (documented in docs/hub.md): carriers recycle phone numbers, and a messenger-verified phone match is
 * treated as the same person. The bot and the page therefore show which account is being entered before it completes.
 * Concurrency: the identity and phone unique indexes are the arbiter; a violation re-runs the decision once and then
 * finds the winner's row.
 */
final class IdentityResolver
{
    public const KNOWN = 'known';

    public const LINKED = 'linked';

    public const CREATED = 'created';

    /** Read-only look at what resolve() would do (for the "which account" confirmation). @return array{outcome: string, user: ?User}|array{error: string} */
    public function preview(string $provider, string $providerUserId, ?string $phone): array
    {
        $known = $this->byIdentity($provider, $providerUserId);
        if ($known !== null) {
            return ['outcome' => self::KNOWN, 'user' => $known];
        }
        if ($phone === null) {
            return ['error' => 'phone_required'];
        }
        $byPhone = User::query()->where('phone', $phone)->first();
        if ($byPhone !== null) {
            return $this->providerTaken($byPhone, $provider) ? ['error' => 'provider_taken'] : ['outcome' => self::LINKED, 'user' => $byPhone];
        }

        return ['outcome' => self::CREATED, 'user' => null];
    }

    /**
     * Sign-in. @return array{outcome: string, user: User}|array{error: string}  error: phone_required | provider_taken | signup_closed | banned
     */
    public function resolve(string $provider, string $providerUserId, ?string $phone, string $name, string $locale): array
    {
        try {
            $r = DB::transaction(fn () => $this->decide($provider, $providerUserId, $phone, $name, $locale));
        } catch (UniqueConstraintViolationException) {
            $r = DB::transaction(fn () => $this->decide($provider, $providerUserId, $phone, $name, $locale));   // a concurrent request won
        }
        if (isset($r['user']) && $r['user']->isBanned()) {
            return ['error' => 'banned'];
        }

        return $r;
    }

    /**
     * Link from a signed-in account. @return array{outcome: string, user: User}|array{error: string}
     * error: identity_taken (another account owns it) | phone_taken (the phone is on another account) | provider_taken | banned
     */
    public function link(User $user, string $provider, string $providerUserId, ?string $phone): array
    {
        try {
            return DB::transaction(fn () => $this->attach($user, $provider, $providerUserId, $phone));
        } catch (UniqueConstraintViolationException) {
            return DB::transaction(fn () => $this->attach($user, $provider, $providerUserId, $phone));
        }
    }

    /** @return array{outcome: string, user: User}|array{error: string} */
    private function attach(User $user, string $provider, string $pid, ?string $phone): array
    {
        $user = User::query()->lockForUpdate()->findOrFail($user->id);
        if ($user->isBanned()) {
            return ['error' => 'banned'];
        }
        $owner = $this->byIdentity($provider, $pid);
        if ($owner !== null) {
            return $owner->id === $user->id ? ['outcome' => self::KNOWN, 'user' => $user] : ['error' => 'identity_taken'];
        }
        if ($this->providerTaken($user, $provider)) {
            return ['error' => 'provider_taken'];
        }
        if ($phone !== null) {
            $other = User::query()->where('phone', $phone)->where('id', '!=', $user->id)->exists();
            if ($other) {
                return ['error' => 'phone_taken'];
            }
            if ($user->phone === null) {
                $user->forceFill(['phone' => $phone, 'phone_verified_at' => now()])->save();
            }
        }
        $this->insertIdentity($user, $provider, $pid);
        Audit::log($user, 'user.identity_linked', 'user', $user->id, null, ['provider' => $provider, 'via' => 'signed_in', 'phone' => $phone === null ? null : Phone::mask($phone)]);

        return ['outcome' => self::LINKED, 'user' => $user];
    }

    /** @return array{outcome: string, user: User}|array{error: string} */
    private function decide(string $provider, string $pid, ?string $phone, string $name, string $locale): array
    {
        $known = $this->byIdentity($provider, $pid, lock: true);
        if ($known !== null) {
            DB::table('user_identities')->where('provider', $provider)->where('provider_user_id', $pid)->update(['last_used_at' => now()]);
            if ($phone !== null && $known->phone === null && ! User::query()->where('phone', $phone)->exists()) {
                $known->forceFill(['phone' => $phone, 'phone_verified_at' => now()])->save();   // backfill for accounts linked earlier
            }

            return ['outcome' => self::KNOWN, 'user' => $known];
        }
        if ($phone === null) {
            return ['error' => 'phone_required'];
        }
        $byPhone = User::query()->where('phone', $phone)->lockForUpdate()->first();
        if ($byPhone !== null) {
            if ($this->providerTaken($byPhone, $provider)) {
                return ['error' => 'provider_taken'];   // that account is linked to a different account of this messenger
            }
            if ($byPhone->isBanned()) {
                return ['error' => 'banned'];
            }
            $this->insertIdentity($byPhone, $provider, $pid);
            Audit::log($byPhone, 'user.identity_linked', 'user', $byPhone->id, null, ['provider' => $provider, 'via' => 'phone_match', 'phone' => Phone::mask($phone)], 'Messenger identity attached to the account that already owns the verified phone number.');

            return ['outcome' => self::LINKED, 'user' => $byPhone];
        }
        if (! Settings::get('signup.enabled')) {
            return ['error' => 'signup_closed'];
        }
        $user = new User;
        $user->forceFill(['name' => mb_substr(trim($name) !== '' ? trim($name) : 'Pisheyar user', 0, 80), 'email' => null, 'password' => null, 'phone' => $phone, 'phone_verified_at' => now(), 'locale' => $locale === 'en' ? 'en' : 'fa'])->save();
        $this->insertIdentity($user, $provider, $pid);
        Audit::log($user, 'user.created_via_messenger', 'user', $user->id, null, ['provider' => $provider, 'phone' => Phone::mask($phone)]);

        return ['outcome' => self::CREATED, 'user' => $user];
    }

    private function byIdentity(string $provider, string $pid, bool $lock = false): ?User
    {
        $row = DB::table('user_identities')->where('provider', $provider)->where('provider_user_id', $pid)->first();
        if ($row === null) {
            return null;
        }
        $q = User::query();

        return ($lock ? $q->lockForUpdate() : $q)->find($row->user_id);
    }

    private function providerTaken(User $user, string $provider): bool
    {
        return DB::table('user_identities')->where('user_id', $user->id)->where('provider', $provider)->exists();
    }

    private function insertIdentity(User $user, string $provider, string $pid): void
    {
        DB::table('user_identities')->insert(['user_id' => $user->id, 'provider' => $provider, 'provider_user_id' => $pid, 'created_at' => now(), 'last_used_at' => now()]);
    }

    /** The "which account" hint: a masked name and email or phone, never the full address. */
    public static function maskedAccount(User $user): string
    {
        $name = mb_substr($user->name, 0, 1).'***';
        if ($user->email !== null) {
            [$local, $domain] = array_pad(explode('@', $user->email, 2), 2, '');

            return $name.' ('.mb_substr($local, 0, 1).'***@'.mb_substr($domain, 0, 1).'***)';
        }

        return $name.($user->phone !== null ? ' ('.Phone::mask($user->phone).')' : '');
    }
}
