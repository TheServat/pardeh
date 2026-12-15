<?php

namespace App\Http\Requests;

use Closure;

class PutLibraryTrackRequest extends LibraryWriteRequest
{
    /** @return array<string, mixed> */
    public function rules(): array
    {
        return parent::rules() + [
            'content' => ['required_unless:deleted,true,1', 'nullable', 'string', 'max:'.config('hub.library.max_content_bytes')],
            'meta' => ['nullable', 'array', function (string $a, mixed $v, Closure $fail): void {
                $json = json_encode($v, JSON_UNESCAPED_UNICODE);
                if ($json === false || strlen($json) > config('hub.library.max_meta_bytes') || ! self::noSecretKeys((array) $v)) {
                    $fail('meta is too large or contains secret-looking keys.');
                }
            }],
        ];
    }
}
