<?php

namespace App\Http\Requests;

class RevisionStoreRequest extends ApiRequest
{
    public function rules(): array
    {
        return self::contentRules();
    }

    /** @return array<string, mixed> */
    public static function contentRules(): array
    {
        return [
            'content' => ['required', 'string', 'max:'.(int) (config('hub.limits.upload_bytes') / 1)],
            'parent_id' => ['nullable', 'integer', 'min:1'],
            'meta' => ['nullable', 'array'],
            'meta.model' => ['nullable', 'string', 'max:80'],
            'meta.provider' => ['nullable', 'string', 'max:40'],
            'meta.mode' => ['nullable', 'string', 'max:40'],
            'meta.cost' => ['nullable', 'numeric', 'min:0', 'max:1000000'],
        ];
    }
}
