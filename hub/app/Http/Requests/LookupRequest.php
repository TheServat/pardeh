<?php

namespace App\Http\Requests;

class LookupRequest extends ApiRequest
{
    public function rules(): array
    {
        return self::identifierRules() + self::fingerprintRules();
    }
}
