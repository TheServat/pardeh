<?php

namespace App\Http\Requests;

class DeviceTokenRequest extends ApiRequest
{
    public function rules(): array
    {
        return ['device_code' => ['required', 'string', 'size:48']];
    }
}
