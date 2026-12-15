<?php

namespace App\Http\Requests;

use App\Domain\Content\PlaylistService;

class PlaylistRequest extends ApiRequest
{
    public function rules(): array
    {
        return [
            'title' => ['required', 'string', 'max:200'],
            'description' => ['nullable', 'string', 'max:1000'],
            'items' => ['required', 'array', 'min:1', 'max:'.PlaylistService::MAX_ITEMS],
            'items.*.title' => ['required', 'string', 'max:300'],
            'items.*.url' => ['nullable', 'string', 'max:600', 'url:http,https'],
        ];
    }
}
