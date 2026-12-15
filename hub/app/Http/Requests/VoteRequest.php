<?php

namespace App\Http\Requests;

class VoteRequest extends ApiRequest
{
    public function rules(): array
    {
        return ['stars' => ['required', 'integer', 'between:1,5']];
    }
}
