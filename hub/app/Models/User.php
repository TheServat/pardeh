<?php

namespace App\Models;

use App\Domain\Messenger\Phone;
use App\Domain\Profile\Username;
use Database\Factories\UserFactory;
use Illuminate\Database\Eloquent\Casts\Attribute;
use Illuminate\Contracts\Auth\MustVerifyEmail;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Foundation\Auth\User as Authenticatable;
use Illuminate\Notifications\Notifiable;
use Illuminate\Support\Carbon;
use Laravel\Sanctum\HasApiTokens;

/**
 * @property int $id
 * @property string $name
 * @property ?string $email
 * @property ?string $phone
 * @property ?string $username
 * @property ?string $username_key
 * @property ?Carbon $username_changed_at
 * @property ?string $avatar_kind
 * @property ?string $avatar_file
 * @property ?string $avatar_status
 * @property ?string $avatar_preset
 * @property ?string $avatar_bg
 * @property int $avatar_version
 * @property ?Carbon $phone_verified_at
 * @property string $role
 * @property ?Carbon $banned_at
 * @property int $reputation
 * @property ?string $totp_secret
 * @property ?Carbon $totp_confirmed_at
 * @property ?string $google_id
 */
class User extends Authenticatable implements MustVerifyEmail
{
    /** @use HasFactory<UserFactory> */
    use HasApiTokens, HasFactory, Notifiable;

    public const ROLE_USER = 'user';

    public const ROLE_MODERATOR = 'moderator';

    public const ROLE_ADMIN = 'admin';

    protected $fillable = ['name', 'email', 'password', 'google_id', 'locale'];

    protected $hidden = ['password', 'remember_token'];

    protected function casts(): array
    {
        return [
            'email_verified_at' => 'datetime',
            'banned_at' => 'datetime',
            'phone_verified_at' => 'datetime',
            'username_changed_at' => 'datetime',
            'password' => 'hashed',
        ];
    }

    /** Every assignment is normalised here, so the unique index always sees E.164 (see Phone). */
    /**
     * The display name and its case-insensitive uniqueness key always change together.
     *
     * @return Attribute<mixed, ?string>
     */
    protected function username(): Attribute
    {
        return Attribute::set(fn (?string $v) => ['username' => $v, 'username_key' => $v === null ? null : Username::key($v)]);
    }

    /** @return Attribute<mixed, ?string> */
    protected function phone(): Attribute
    {
        return Attribute::set(fn (?string $v) => $v === null ? null : (Phone::normalise($v) ?? throw new \InvalidArgumentException('Invalid phone number.')));
    }

    /** A messenger-only account has no email; its verified phone stands in, so the `verified` middleware lets it through. */
    public function hasVerifiedEmail(): bool
    {
        return $this->email === null ? $this->phone_verified_at !== null : $this->email_verified_at !== null;
    }

    public function sendEmailVerificationNotification(): void
    {
        if ($this->email !== null) {
            parent::sendEmailVerificationNotification();
        }
    }

    public function isAdmin(): bool
    {
        return $this->role === self::ROLE_ADMIN;
    }

    public function isModerator(): bool
    {
        return $this->isAdmin() || $this->role === self::ROLE_MODERATOR;
    }

    public function isBanned(): bool
    {
        return $this->banned_at !== null;
    }
}
