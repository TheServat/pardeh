<?php

namespace App\Http\Requests;

use App\Domain\Sync\SyncSchemas;

/** Shared envelope of the private-library writes: who wrote it, when (HLC) and whether it is a tombstone. */
abstract class LibraryWriteRequest extends ApiRequest
{
    public const LANG = '/^[a-z]{2,3}(-[A-Za-z0-9]{1,8})?$/';

    public const TRACK_ID = '/^[A-Za-z0-9._-]{1,40}$/';

    /** @return array<string, mixed> */
    public function rules(): array
    {
        return [
            'device_id' => ['required', 'string', 'max:40', 'regex:/^[A-Za-z0-9._-]+$/'],
            'hlc' => ['required', 'string', 'regex:/^\d{15}\.\d{5}$/'],
            'deleted' => ['sometimes', 'boolean'],
        ];
    }

    public function isDeletion(): bool
    {
        return $this->boolean('deleted');
    }

    /** Rejects keys that look like secrets, at any depth (the same rule as the sync settings). */
    protected static function noSecretKeys(array $data): bool
    {
        foreach ($data as $k => $v) {
            if (is_string($k) && SyncSchemas::secretLike($k)) {
                return false;
            }
            if (is_array($v) && ! self::noSecretKeys($v)) {
                return false;
            }
        }

        return true;
    }
}
