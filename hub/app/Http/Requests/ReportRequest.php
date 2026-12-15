<?php

namespace App\Http\Requests;

use App\Domain\Moderation\ReportService;
use Illuminate\Validation\Rule;

class ReportRequest extends ApiRequest
{
    public function rules(): array
    {
        return [
            'revision_id' => ['nullable', 'integer', 'min:1', 'required_without_all:video_id,playlist_id,profile_id,comment_id,roadmap_id'],
            'video_id' => ['nullable', 'integer', 'min:1'],
            'playlist_id' => ['nullable', 'integer', 'min:1'],
            'profile_id' => ['nullable', 'integer', 'min:1'],
            'comment_id' => ['nullable', 'integer', 'min:1'],
            'roadmap_id' => ['nullable', 'integer', 'min:1'],
            'reason' => ['required', Rule::in(ReportService::REASONS)],
            'note' => ['nullable', 'string', 'max:500'],
        ];
    }
}
