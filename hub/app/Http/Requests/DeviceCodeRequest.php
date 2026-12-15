<?php

namespace App\Http\Requests;

class DeviceCodeRequest extends ApiRequest
{
    public function rules(): array
    {
        return ['name' => ['required', 'string', 'max:80'], 'platform' => ['required', 'string', 'in:windows,macos,linux,android,ios,web,other']];
    }
}
