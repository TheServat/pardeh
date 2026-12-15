<?php

return [
    'timezone' => 'Asia/Tehran',                 // day, week (starts Saturday) and month (Solar Hijri) boundaries of the leaderboard

    // The single place that defines leaderboard "production". Documented in docs/hub.md ("Leaderboard").
    'points' => [
        'revision' => ['base' => 3, 'bytes_per_bonus' => 3000, 'max_bonus' => 5],   // a published subtitle: base plus 1 per ~50 cues, up to max_bonus
        'summary' => 4,                           // a published summary
        'fork_default' => 8,                      // your fork of somebody else's revision became the track default
        'star' => 1,                              // somebody else rated your revision 4 or 5 stars
        'like' => 1,                              // somebody else liked your revision
        'roadmap_publish' => ['base' => 5, 'per_lesson' => 1, 'max_lessons' => 20],   // a published roadmap, by its real lessons
        'roadmap_start' => 1,                     // another user started your roadmap
        'roadmap_complete' => 3,                  // another user completed it
        'roadmap_like' => 1,
        'roadmap_save' => 1,
        'language_weight' => ['fa' => 1.0, 'en' => 1.0, 'default' => 0.7],
    ],

    // Anti-farming caps, applied per period when the leaderboard is aggregated.
    'caps' => [
        'subtitle_per_video_day' => 12,           // all subtitle points of one user on one video in one day
        'stars_per_day' => 30,                    // star and like points of one user in one day
        'roadmap_per_day' => 40,
    ],

    'aggregate_every_seconds' => 60,              // the live update never runs more often than this

    'new_account_days' => 7,                      // younger accounts must solve the Kelid puzzle to comment
    'comment_rate' => ['per_minute' => 6, 'per_hour' => 60],
    'report_rate' => ['per_hour' => 10],
    'feed' => ['page' => 12, 'candidates' => 150, 'half_life_days' => 5],
];
