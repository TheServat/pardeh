<?php

return [
    'github_repo' => env('HUB_GITHUB_REPO', 'TheServat/pardeh'),
    // Public source link; the repository may be renamed, so it is configuration (and an admin setting).
    'repo_url' => env('OLY_REPO_URL', 'https://github.com/TheServat/pardeh'),
    'contact_email' => env('HUB_CONTACT_EMAIL', 'hello@pisheyar.com'),

    'limits' => [
        'upload_bytes' => 2 * 1024 * 1024,      // far below the Cloudflare free-plan 100 MB body cap
        'max_cues' => 20000,
        'max_cue_chars' => 2000,
        'text_bytes' => 200 * 1024,             // summaries, chapters, glossaries
        'fingerprint_hashes' => 20000,
        'lookup_identifiers' => 16,
    ],

    'identity' => [
        'duration_bucket_s' => 2,               // candidates come from bucket-1..bucket+1, then |diff| <= max_duration_diff
        'index_hashes' => 128,                  // number of head hashes of a stored fingerprint that enter the index
        'query_hashes' => 512,                  // number of client hashes used to look up candidates
        'stored_seconds' => 180,                // only the head of the audio is stored (no middle window)
        'max_duration_diff' => 2,
        'compare_hashes' => 400,
        'max_offset_hashes' => 300,             // about 37 s either way
        'min_overlap' => 80,
        'threshold' => 0.72,                    // 1 - bit error rate
        'max_candidates' => 12,
        'hash_seconds' => 0.1238,               // one chromaprint item
    ],

    'content' => [
        'snapshot_every' => 8,                  // a full snapshot every K generations
        'snapshot_ratio' => 0.4,                // or when the patch exceeds 40% of the full size
        'compact_after_days' => 0,              // 0 disables pruning of dead-end forks
        'min_votes' => 3,                       // Wilson ordering needs this many votes to beat the original
    ],

    'search' => [
        'strategy' => env('HUB_SEARCH_STRATEGY', 'auto'),   // auto | fulltext | grams
        'cache_ttl' => 60,
        'candidates' => 300,                    // best N documents considered per query (keyset paging runs over them)
        'page_size' => 20,
        'weights' => [
            'popularity' => 1.0,                // multiplies log(1 + popularity)
            'quality' => 0.5,                   // share of the Wilson score in the quality factor
            'recency' => 0.3,                   // share of the recency decay
            'half_life_days' => 90,
        ],
    ],

    'reputation' => [
        'upload' => 5,
        'default_fork' => 10,
        'star' => 1,
        'daily_cap' => 60,
    ],

    'sync' => [
        'max_record_bytes' => 64 * 1024,
        'quota_bytes' => 50 * 1024 * 1024,
        'max_batch' => 200,
        'tombstone_days' => 90,
        'collections' => [
            'vocabulary', 'known_words', 'review_log', 'bookmarks', 'notes', 'positions', 'watch_time',
            'playlists', 'sync_offsets', 'selected_forks', 'glossary_edits', 'subscriptions', 'settings',
        ],
    ],

    // Private library: a user's own subtitle tracks for YouTube videos, synced between their devices (never public).
    'library' => [
        'max_content_bytes' => 3 * 1024 * 1024,   // one track, inflated WebVTT/SRT
        'max_meta_bytes' => 2048,
        'quota_bytes' => 100 * 1024 * 1024,       // stored (gzip) size of all live tracks of one user
        'page_size' => 100,
        'thumbnail_hosts' => ['i.ytimg.com', 'img.youtube.com'],
    ],

    // Peers (for example the reverse-proxy container) whose X-Forwarded-For is believed. Comma separated CIDRs.
    'trusted_proxies' => array_filter(explode(',', (string) env('HUB_TRUSTED_PROXIES', ''))),
    // Direct hosts without Cloudflare that serve the apps' API and /up only (comma separated, exact host names).
    'api_fallback_hosts' => array_values(array_filter(array_map('trim', explode(',', strtolower((string) env('HUB_API_FALLBACK_HOSTS', '')))))),
    'hsts_max_age' => (int) env('HUB_HSTS_MAX_AGE', 86400),

    'cloudflare' => [
        'enabled' => env('HUB_BEHIND_CLOUDFLARE', true),
        'ips_v4_url' => 'https://www.cloudflare.com/ips-v4',
        'ips_v6_url' => 'https://www.cloudflare.com/ips-v6',
        // Last known good ranges, refreshed weekly by `hub:refresh-cloudflare-ips`.
        'fallback_ranges' => [
            '173.245.48.0/20', '103.21.244.0/22', '103.22.200.0/22', '103.31.4.0/22', '141.101.64.0/18',
            '108.162.192.0/18', '190.93.240.0/20', '188.114.96.0/20', '197.234.240.0/22', '198.41.128.0/17',
            '162.158.0.0/15', '104.16.0.0/13', '104.24.0.0/14', '172.64.0.0/13', '131.0.72.0/22',
            '2400:cb00::/32', '2606:4700::/32', '2803:f800::/32', '2405:b500::/32', '2405:8100::/32',
            '2a06:98c0::/29', '2c0f:f248::/32',
        ],
    ],

    'releases' => [
        'api' => 'https://api.github.com/repos/%s/releases/latest',
        'mirror' => env('HUB_MIRROR_RELEASES', false),
        'token' => env('GITHUB_TOKEN'),
        'timeout' => 10,
    ],

    'moderation' => [
        'reports_hide_threshold' => 5,
    ],
    'profile' => [
        // Offensive terms for usernames (comma separated, compared by uniqueness key). The moderation work can replace the TermScreen.
        'blocked_terms' => array_values(array_filter(array_map('trim', explode(',', (string) env('HUB_BLOCKED_USERNAME_TERMS', ''))))),
        // Uploaded avatars: "auto" approves at once; "manual" keeps them pending (only the uploader sees them) until a moderator approves.
        'avatar_policy' => env('HUB_AVATAR_POLICY', 'auto'),
        'avatar_max_bytes' => 2 * 1024 * 1024,
        'avatar_max_pixels' => 12_000_000,          // decoded size guard against decompression bombs (GD needs about 4 bytes a pixel)
        'username_cooldown_days' => 30,
    ],
];
