<?php

return [
    // Layer 1 (term lists) is always on. Items scoring at least this are queued for review.
    'min_score' => (float) env('MODERATION_MIN_SCORE', 0.5),
    'excerpt_chars' => 3600,                  // the most text one external call may carry (title + sampled cues)
    'scan_chars' => 60000,                    // the most text layer 1 reads per item

    // Layer 2a: OpenAI moderation endpoint (free to use, covers sexual / hate / violence / harassment). Off without a key.
    'openai' => [
        'key' => env('MODERATION_OPENAI_KEY'),
        'base_url' => env('MODERATION_OPENAI_BASE_URL', 'https://api.openai.com/v1'),
        'model' => env('MODERATION_OPENAI_MODEL', 'omni-moderation-latest'),
        'min_score' => 0.4,
    ],

    // Layer 2b: any OpenAI-compatible chat API (OpenRouter, Gemini's compatible endpoint, ...) for "political" and
    // "irrelevant to language learning and entertainment", which moderation APIs do not cover. Off without base URL, key and model.
    'llm' => [
        'base_url' => env('MODERATION_LLM_BASE_URL'),
        'key' => env('MODERATION_LLM_KEY'),
        'model' => env('MODERATION_LLM_MODEL'),
        'min_score' => 0.6,
    ],

    // Layer 3: YouTube Data API metadata (category, age restriction, made for kids). Off without a key.
    'youtube' => [
        'key' => env('YOUTUBE_API_KEY'), // one key: the same env var feeds services.youtube (roadmap editor)
        'base_url' => 'https://www.googleapis.com/youtube/v3',
        'cache_hours' => 168,
    ],

    // Shared safety limits for every external call.
    'http' => [
        'timeout' => (int) env('MODERATION_TIMEOUT', 8),
        'retries' => 2,                       // extra attempts after the first, with exponential backoff and jitter
        'retry_base_ms' => (int) env('MODERATION_RETRY_BASE_MS', 400),
        'daily_budget' => (int) env('MODERATION_DAILY_BUDGET', 2000),   // calls per provider per day; 0 = unlimited
        'breaker_failures' => 5,              // consecutive failures that open the circuit
        'breaker_seconds' => 300,
    ],

    'queue' => 'default',
];
