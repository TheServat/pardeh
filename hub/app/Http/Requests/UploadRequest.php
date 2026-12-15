<?php

namespace App\Http\Requests;

use App\Models\Track;
use Illuminate\Validation\Rule;

class UploadRequest extends ApiRequest
{
    public function rules(): array
    {
        return [
            'private' => ['sometimes', 'boolean'],
            'video' => ['required', 'array'],
            'video.title' => ['required', 'string', 'max:300'],
            'video.channel' => ['nullable', 'string', 'max:150'],
            'video.duration_s' => ['nullable', 'integer', 'min:1', 'max:1000000'],
            ...self::identifierRules('video.'),
            ...self::fingerprintRules('video.fingerprint'),
            'kind' => ['required', Rule::in(array_keys(Track::KINDS))],
            'language' => ['required', 'string', 'regex:/^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/'],
            ...RevisionStoreRequest::contentRules(),
        ];
    }
}
