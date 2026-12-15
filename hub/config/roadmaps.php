<?php

return [
    'levels' => ['beginner', 'intermediate', 'advanced'],
    'page_size' => 12,
    'limits' => [
        'admin_steps' => 300,
        'user_steps' => 80,
        'user_sections' => 20,
        'user_roadmaps' => 30,              // total per user (drafts included)
        'user_publish_per_day' => 3,        // publish actions per rolling 24 h
        'user_min_account_hours' => 24,     // a new account waits this long before its first publish
    ],
    'search' => ['candidates' => 120, 'suggest_ttl' => 60, 'vocab_ttl' => 600],
    // Learner-count display and ranking weights; relevance dominates, the rest breaks ties.
    'weights' => ['featured' => 0.06, 'level' => 0.05, 'popularity' => 0.05, 'official' => 0.04],
];
