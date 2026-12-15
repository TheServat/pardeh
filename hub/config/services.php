<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Third Party Services
    |--------------------------------------------------------------------------
    |
    | This file is for storing the credentials for third party services such
    | as Mailgun, Postmark, AWS and more. This file provides the de facto
    | location for this type of information, allowing packages to have
    | a conventional file to locate the various service credentials.
    |
    */

    'postmark' => [
        'key' => env('POSTMARK_API_KEY'),
    ],

    'resend' => [
        'key' => env('RESEND_API_KEY'),
    ],

    'ses' => [
        'key' => env('AWS_ACCESS_KEY_ID'),
        'secret' => env('AWS_SECRET_ACCESS_KEY'),
        'region' => env('AWS_DEFAULT_REGION', 'us-east-1'),
    ],

    'google' => [
        'client_id' => env('GOOGLE_CLIENT_ID'),
        'client_secret' => env('GOOGLE_CLIENT_SECRET'),
        'redirect' => env('GOOGLE_REDIRECT_URI', rtrim((string) env('APP_URL'), '/').'/auth/google/callback'),
    ],

    // Telegram sign-in is OpenID Connect (client id = bot id, secret from BotFather > Login Widget, not the bot token).
    'telegram' => [
        'client_id' => env('TELEGRAM_CLIENT_ID'),
        'client_secret' => env('TELEGRAM_CLIENT_SECRET'),
        'username' => env('TELEGRAM_BOT_USERNAME'),
        'issuer' => 'https://oauth.telegram.org',
        'authorize_url' => 'https://oauth.telegram.org/auth',
        'token_url' => 'https://oauth.telegram.org/token',
        'jwks_url' => 'https://oauth.telegram.org/.well-known/jwks.json',
    ],

    // Bale has no login product, so sign-in goes through the bot (deep link, contact, confirm). Bale's setWebhook has no
    // secret-token header, so the webhook URL itself carries a long random secret.
    'bale' => [
        'token' => env('BALE_BOT_TOKEN'),
        'username' => env('BALE_BOT_USERNAME'),
        'webhook_secret' => env('BALE_WEBHOOK_SECRET'),
        'api' => 'https://tapi.bale.ai',
        'link' => 'https://ble.ir',
    ],
    // Optional: gives the roadmap editor the video duration (the title and channel come from oEmbed without a key).
    'youtube' => ['key' => env('YOUTUBE_API_KEY')],
    // GA4 measurement ID for the consent-gated analytics on public site pages; empty disables it.
    'google_analytics' => ['id' => env('GA_MEASUREMENT_ID', 'G-RXXJDHL8EL')],

    'slack' => [
        'notifications' => [
            'bot_user_oauth_token' => env('SLACK_BOT_USER_OAUTH_TOKEN'),
            'channel' => env('SLACK_BOT_USER_DEFAULT_CHANNEL'),
        ],
    ],

];
