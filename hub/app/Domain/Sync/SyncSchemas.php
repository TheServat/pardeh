<?php

namespace App\Domain\Sync;

use Illuminate\Support\Facades\Validator;

/** Per-collection validation of record payloads (the trust boundary of the sync protocol). */
final class SyncSchemas
{
    /** Collections whose records are immutable events: a later write of an existing id is a no-op. */
    public const APPEND_ONLY = ['review_log'];

    /** Keys that must never be synced (API keys, cookies, the LAN token, anything in secrets.json). */
    private const FORBIDDEN = ['api_key', 'apikey', 'secret', 'cookie', 'token', 'password', 'authorization'];

    /** @return array<string, array<string, mixed>> */
    public static function rules(): array
    {
        $ref = ['video_ref' => ['required', 'string', 'max:300']];

        return [
            'vocabulary' => ['word' => ['required', 'string', 'max:120'], 'lang' => ['nullable', 'string', 'max:8'], 'translation' => ['nullable', 'string', 'max:1000'],
                'context' => ['nullable', 'string', 'max:2000'], 'video_ref' => ['nullable', 'string', 'max:300'], 'created_at' => ['nullable', 'integer']],
            'known_words' => ['word' => ['required', 'string', 'max:120'], 'lang' => ['nullable', 'string', 'max:8'], 'known' => ['required', 'boolean']],
            'review_log' => ['card_id' => ['required', 'string', 'max:64'], 'rating' => ['required', 'integer', 'between:1,4'], 'reviewed_at' => ['required', 'integer', 'min:0'],
                'elapsed_ms' => ['nullable', 'integer', 'min:0']],
            'bookmarks' => $ref + ['position_s' => ['required', 'numeric', 'min:0', 'max:1000000'], 'label' => ['nullable', 'string', 'max:300']],
            'notes' => $ref + ['position_s' => ['nullable', 'numeric', 'min:0', 'max:1000000'], 'text' => ['required', 'string', 'max:5000']],
            'positions' => $ref + ['position_s' => ['required', 'numeric', 'min:0', 'max:1000000'], 'watched' => ['required', 'boolean'], 'duration_s' => ['nullable', 'numeric', 'min:0']],
            'watch_time' => ['day' => ['required', 'date_format:Y-m-d'], 'seconds' => ['required', 'integer', 'min:0', 'max:86400']],
            'playlists' => ['title' => ['required', 'string', 'max:200'], 'items' => ['required', 'array', 'max:500'], 'items.*.video_ref' => ['required', 'string', 'max:300'],
                'items.*.title' => ['nullable', 'string', 'max:300']],
            'sync_offsets' => $ref + ['offset_ms' => ['required', 'integer', 'between:-3600000,3600000']],
            'selected_forks' => $ref + ['track' => ['required', 'string', 'max:40'], 'revision_id' => ['required', 'integer', 'min:1']],
            'glossary_edits' => $ref + ['term' => ['required', 'string', 'max:200'], 'translation' => ['nullable', 'string', 'max:1000']],
            'subscriptions' => ['kind' => ['required', 'in:channel,playlist'], 'url' => ['required', 'string', 'max:600'], 'title' => ['nullable', 'string', 'max:300']],
            'settings' => ['key' => ['required', 'string', 'max:80', 'regex:/^[a-z0-9_.-]+$/i'], 'value' => ['present']],
        ];
    }

    /** @param  array<string, mixed>  $data */
    public static function validate(string $collection, array $data): ?string
    {
        $rules = self::rules()[$collection] ?? null;
        if ($rules === null) {
            return 'unknown collection';
        }
        $v = Validator::make($data, $rules);
        if ($v->fails()) {
            return (string) $v->errors()->first();
        }
        foreach (array_keys($data) as $key) {
            if (self::secretLike((string) $key)) {
                return 'secrets must not be synced';
            }
        }
        if ($collection === 'settings' && self::secretLike((string) $data['key'])) {
            return 'secrets must not be synced';
        }

        return null;
    }

    public static function secretLike(string $name): bool
    {
        $n = strtolower($name);
        foreach (self::FORBIDDEN as $bad) {
            if (str_contains($n, $bad)) {
                return true;
            }
        }

        return false;
    }
}
