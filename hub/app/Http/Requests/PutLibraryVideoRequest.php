<?php

namespace App\Http\Requests;

use Closure;

class PutLibraryVideoRequest extends LibraryWriteRequest
{
    /** @return array<string, mixed> */
    public function rules(): array
    {
        return parent::rules() + [
            'video' => ['nullable', 'array'],
            'video.title' => ['required_with:video', 'string', 'max:300'],
            'video.channel' => ['nullable', 'string', 'max:150'],
            'video.duration_s' => ['nullable', 'integer', 'min:0', 'max:1000000'],
            'video.thumbnail_url' => ['nullable', 'string', 'max:300', function (string $a, mixed $v, Closure $fail): void {
                $p = parse_url((string) $v);
                if (($p['scheme'] ?? '') !== 'https' || ! in_array(strtolower($p['host'] ?? ''), config('hub.library.thumbnail_hosts'), true) || isset($p['user'])) {
                    $fail('The thumbnail must be an https URL on a YouTube image host.');
                }
            }],
            'video.languages' => ['nullable', 'array', 'max:8'],
            'video.languages.*' => ['string', 'regex:'.self::LANG],
            'video.active' => ['nullable', 'array', 'max:8', function (string $a, mixed $v, Closure $fail): void {
                foreach ((array) $v as $lang => $track) {
                    if (! is_string($track) || preg_match(self::LANG, (string) $lang) !== 1 || preg_match(self::TRACK_ID, $track) !== 1) {
                        $fail('active must map a language code to a track id.');
                    }
                }
            }],
            'video.position_s' => ['nullable', 'numeric', 'min:0', 'max:10000000'],
            'video.watched' => ['nullable', 'boolean'],
        ];
    }
}
