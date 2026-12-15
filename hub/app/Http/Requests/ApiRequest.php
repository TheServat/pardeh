<?php

namespace App\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;

/** Base for API form requests. Authorisation is explicit in the controllers through policies. */
abstract class ApiRequest extends FormRequest
{
    public function authorize(): bool
    {
        return true;
    }

    /** Generator metadata (model, provider, mode, cost), validated and without empty values.
     *
     * @return array<string, mixed>
     */
    public function meta(): array
    {
        return array_filter((array) $this->validated('meta', []), fn ($v) => $v !== null);
    }

    /** @return array<string, mixed> */
    protected static function fingerprintRules(string $prefix = 'fingerprint'): array
    {
        return [
            $prefix => ['nullable', 'array'],
            "$prefix.duration" => ['required_with:'.$prefix, 'integer', 'min:1', 'max:100000'],
            "$prefix.hashes" => ['required_with:'.$prefix, 'array', 'min:80', 'max:'.config('hub.limits.fingerprint_hashes')],
            "$prefix.hashes.*" => ['integer', 'min:0', 'max:4294967295'],
        ];
    }

    /** @return array<string, mixed> */
    protected static function identifierRules(string $prefix = ''): array
    {
        return [
            $prefix.'urls' => ['nullable', 'array', 'max:'.config('hub.limits.lookup_identifiers')],
            $prefix.'urls.*' => ['string', 'max:2048'],
            $prefix.'oshash' => ['nullable', 'string', 'regex:/^[0-9a-fA-F]{16}$/'],
            $prefix.'imdb' => ['nullable', 'string', 'regex:/^tt\d{6,10}$/'],
        ];
    }
}
