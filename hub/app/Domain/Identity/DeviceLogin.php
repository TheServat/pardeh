<?php

namespace App\Domain\Identity;

use App\Models\Device;
use App\Models\User;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

/**
 * Device authorisation flow (RFC 8628 style). The app gets a device_code (kept secret, only its hash is stored) and a
 * short user_code; the user approves the user_code on the website while signed in; the app polls and receives a
 * Sanctum personal access token exactly once. Passwords never reach an app.
 */
final class DeviceLogin
{
    public const TTL_MINUTES = 15;

    public const INTERVAL_SECONDS = 5;

    private const ALPHABET = 'BCDFGHJKLMNPQRSTVWXZ23456789';   // no vowels or look-alikes

    /** @return array{device_code: string, user_code: string, expires_in: int, interval: int} */
    public function start(string $name, string $platform): array
    {
        for ($attempt = 0; $attempt < 5; $attempt++) {
            $deviceCode = Str::random(48);
            $userCode = $this->userCode();
            $inserted = DB::table('device_codes')->insertOrIgnore([
                'device_code_hash' => hash('sha256', $deviceCode), 'user_code' => $userCode, 'name' => $name, 'platform' => $platform,
                'expires_at' => now()->addMinutes(self::TTL_MINUTES),
            ]);
            if ($inserted === 1) {   // a collision on the unique user_code just retries with a new one
                return ['device_code' => $deviceCode, 'user_code' => $userCode, 'expires_in' => self::TTL_MINUTES * 60, 'interval' => self::INTERVAL_SECONDS];
            }
        }
        throw new \RuntimeException('Could not allocate a device code.');
    }

    /** Approves (or denies) a pending code for the signed-in user. Returns false for an unknown, expired or used code. */
    public function decide(User $user, string $userCode, bool $approve): bool
    {
        $code = strtoupper(str_replace([' ', '-'], '', $userCode));
        $code = strlen($code) === 8 ? substr($code, 0, 4).'-'.substr($code, 4) : $code;

        return DB::table('device_codes')->where('user_code', $code)->whereNull('user_id')->whereNull('consumed_at')->where('expires_at', '>', now())
            ->update($approve ? ['user_id' => $user->id, 'approved_at' => now()] : ['denied_at' => now()]) === 1;
    }

    /**
     * Polled by the app. status: pending | slow_down | approved (with token) | denied | expired.
     * The token is minted inside a transaction that also marks the code consumed (single use).
     *
     * @return array{status: string, token?: string, device_id?: int}
     */
    public function poll(string $deviceCode): array
    {
        return DB::transaction(function () use ($deviceCode): array {
            $row = DB::table('device_codes')->where('device_code_hash', hash('sha256', $deviceCode))->lockForUpdate()->first();
            if ($row === null || $row->consumed_at !== null || $row->expires_at < now()->toDateTimeString()) {
                return ['status' => 'expired'];
            }
            if ($row->denied_at !== null) {
                return ['status' => 'denied'];
            }
            if ($row->approved_at === null) {
                $tooFast = $row->last_polled_at !== null && now()->diffInSeconds($row->last_polled_at, true) < self::INTERVAL_SECONDS - 1;
                DB::table('device_codes')->where('id', $row->id)->update(['last_polled_at' => now()]);

                return ['status' => $tooFast ? 'slow_down' : 'pending'];
            }
            $user = User::query()->findOrFail($row->user_id);
            if ($user->isBanned()) {
                return ['status' => 'denied'];
            }
            $token = $user->createToken($row->name.' ('.$row->platform.')');
            $device = Device::query()->create(['user_id' => $user->id, 'token_id' => $token->accessToken->id, 'name' => $row->name, 'platform' => $row->platform]);
            DB::table('device_codes')->where('id', $row->id)->update(['consumed_at' => now()]);

            return ['status' => 'approved', 'token' => $token->plainTextToken, 'device_id' => $device->id];
        });
    }

    /** Revokes the device's token. Returns false when the device is not the user's. */
    public function revoke(User $user, int $deviceId): bool
    {
        return DB::transaction(function () use ($user, $deviceId): bool {
            $device = Device::query()->where('user_id', $user->id)->whereNull('revoked_at')->lockForUpdate()->find($deviceId);
            if ($device === null) {
                return false;
            }
            if ($device->token_id !== null) {
                $user->tokens()->whereKey($device->token_id)->delete();
            }
            $device->update(['token_id' => null, 'revoked_at' => now()]);

            return true;
        });
    }

    private function userCode(): string
    {
        $s = '';
        for ($i = 0; $i < 8; $i++) {
            $s .= self::ALPHABET[random_int(0, strlen(self::ALPHABET) - 1)];
        }

        return substr($s, 0, 4).'-'.substr($s, 4);
    }
}
