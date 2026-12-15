<?php

namespace App\Http\Requests;

class SelectionRequest extends ApiRequest
{
    public function rules(): array
    {
        return ['revision_id' => ['required', 'integer', 'min:1']];
    }
}
