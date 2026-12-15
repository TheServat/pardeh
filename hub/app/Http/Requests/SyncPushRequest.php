<?php

namespace App\Http\Requests;

class SyncPushRequest extends ApiRequest
{
    public function rules(): array
    {
        return [
            'device_id' => ['required', 'string', 'max:40', 'regex:/^[A-Za-z0-9._-]+$/'],
            'changes' => ['required', 'array', 'min:1', 'max:'.config('hub.sync.max_batch')],
            'changes.*.collection' => ['required', 'string', 'max:24'],
            'changes.*.record_id' => ['required', 'string', 'max:36'],
            'changes.*.hlc' => ['required', 'string', 'max:24'],
            'changes.*.deleted' => ['sometimes', 'boolean'],
            'changes.*.data' => ['nullable', 'array'],
        ];
    }
}
