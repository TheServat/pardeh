<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // Content-addressed storage shared by every revision (sha256 of the stored payload).
        Schema::create('blobs', function (Blueprint $t) {
            $t->binary('sha256', 32, true)->primary();
            $t->unsignedTinyInteger('codec');                 // 0 raw, 1 gzip, 2 zstd
            $t->unsignedInteger('original_size');
            $t->unsignedInteger('refs')->default(0);
            $t->timestamp('orphaned_at')->nullable();
            $t->binary('data');
        });

        Schema::create('videos', function (Blueprint $t) {
            $t->id();
            $t->string('title', 300);
            $t->string('channel', 150)->nullable();
            $t->unsignedInteger('duration_s')->nullable();
            $t->unsignedTinyInteger('platform')->default(0);  // 0 other 1 youtube 2 aparat 3 vimeo 4 dailymotion 5 file
            $t->boolean('has_subtitle')->default(false);
            $t->boolean('has_summary')->default(false);
            $t->foreignId('created_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('hidden_at')->nullable();
            $t->timestamps();
            $t->index(['has_subtitle', 'hidden_at', 'id']);
        });

        Schema::create('video_identifiers', function (Blueprint $t) {
            $t->id();
            $t->foreignId('video_id')->constrained()->cascadeOnDelete();
            $t->unsignedTinyInteger('type');                   // 1 url 2 oshash 3 imdb
            $col = $t->string('value', 190);
            if (DB::getDriverName() === 'mysql') {
                $col->charset('ascii')->collation('ascii_bin');
            }
            $t->unique(['type', 'value']);
        });

        Schema::create('fingerprints', function (Blueprint $t) {
            $t->id();
            $t->foreignId('video_id')->constrained()->cascadeOnDelete();
            $t->unsignedInteger('duration_s');
            $t->binary('data');                          // gzip(pack('V*', hashes)), first ~180 s only
        });

        Schema::create('fingerprint_index', function (Blueprint $t) {
            $t->integer('bucket');
            $t->integer('prefix');                 // signed 32-bit (PostgreSQL has no unsigned integers)
            $t->unsignedBigInteger('fingerprint_id');
            $t->primary(['bucket', 'prefix', 'fingerprint_id']);
            $t->index('fingerprint_id');
        });

        Schema::create('tracks', function (Blueprint $t) {
            $t->id();
            $t->foreignId('video_id')->constrained()->cascadeOnDelete();
            $t->string('language', 8);
            $t->unsignedTinyInteger('kind');                   // 1 subtitle 2 summary 3 chapters 4 glossary
            $t->unsignedBigInteger('default_revision_id')->nullable();
            $t->binary('cache_blob', 32, true)->nullable();     // reconstructed default revision (full text)
            $t->timestamps();
            $t->unique(['video_id', 'kind', 'language']);
        });

        Schema::create('revisions', function (Blueprint $t) {
            $t->id();
            $t->foreignId('track_id')->constrained()->cascadeOnDelete();
            $t->unsignedBigInteger('parent_id')->nullable()->index();
            $t->foreignId('user_id')->nullable()->constrained()->nullOnDelete();
            $t->boolean('is_snapshot')->default(true);
            $t->unsignedTinyInteger('depth')->default(0);       // generations since the last snapshot
            $t->binary('blob_sha', 32, true);
            $t->binary('content_hash', 32, true);
            $t->unsignedInteger('size');                        // canonical full size in bytes
            $t->unsignedInteger('stars_count')->default(0);
            $t->unsignedInteger('stars_sum')->default(0);
            $t->float('score')->default(0);                     // Wilson lower bound over stars
            $t->json('meta')->nullable();                       // model, provider, mode, cost
            $t->timestamp('hidden_at')->nullable();
            $t->timestamp('created_at')->useCurrent();
            $t->unique(['track_id', 'content_hash']);
            $t->index(['track_id', 'score']);
            $t->index('blob_sha');
        });

        Schema::create('votes', function (Blueprint $t) {
            $t->foreignId('revision_id')->constrained()->cascadeOnDelete();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->unsignedTinyInteger('stars');
            $t->timestamps();
            $t->primary(['revision_id', 'user_id']);
            $t->index('user_id');
        });

        Schema::create('user_selections', function (Blueprint $t) {
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->foreignId('track_id')->constrained()->cascadeOnDelete();
            $t->foreignId('revision_id')->constrained()->cascadeOnDelete();
            $t->primary(['user_id', 'track_id']);
        });

        // Daily aggregates: one upserted row per (video, day, metric), never one row per event.
        Schema::create('daily_counters', function (Blueprint $t) {
            $t->unsignedBigInteger('video_id');
            $t->date('day');
            $t->unsignedTinyInteger('metric');                  // 1 download 2 view 3 vote
            $t->unsignedInteger('count')->default(0);
            $t->primary(['video_id', 'day', 'metric']);
            $t->index(['day', 'metric']);
        });

        Schema::create('video_stats', function (Blueprint $t) {  // rolled-up lifetime totals
            $t->unsignedBigInteger('video_id')->primary();
            $t->unsignedInteger('downloads')->default(0);
            $t->unsignedInteger('views')->default(0);
            $t->unsignedInteger('votes')->default(0);
        });

        Schema::create('search_docs', function (Blueprint $t) {
            $t->id();
            $t->unsignedBigInteger('video_id');
            $t->unsignedBigInteger('track_id')->nullable()->unique();  // null = the title/channel document
            $t->string('language', 8)->default('');
            $t->unsignedTinyInteger('kind')->default(0);        // 0 title, else track kind
            $t->unsignedTinyInteger('platform')->default(0);
            $t->unsignedInteger('duration_s')->nullable();
            $t->boolean('has_summary')->default(false);
            $t->float('quality')->default(0);
            $t->timestamp('created_at')->useCurrent();
            $t->mediumText('body');                             // normalised text, one cue per line
            $t->binary('starts')->nullable();                   // packed uint32 cue start (ms), same order as lines
            $t->index('video_id');
            $t->index(['language', 'kind']);
        });

        Schema::create('search_grams', function (Blueprint $t) {  // fallback index for engines without ngram FULLTEXT
            $t->integer('gram');                   // crc32 of a 3-char gram, 31 bits
            $t->unsignedBigInteger('doc_id');
            $t->primary(['gram', 'doc_id']);
            $t->index('doc_id');
        });

        Schema::create('search_terms', function (Blueprint $t) {
            $t->string('term', 40)->primary();
            $t->unsignedInteger('freq')->default(1);
        });

        if (DB::getDriverName() === 'mysql') {
            // Laravel's binary() is a 64 KB BLOB on MySQL; payloads need MEDIUMBLOB.
            DB::statement('ALTER TABLE blobs MODIFY data MEDIUMBLOB NOT NULL');
            DB::statement('ALTER TABLE fingerprints MODIFY data MEDIUMBLOB NOT NULL');
            DB::statement('ALTER TABLE search_docs MODIFY starts MEDIUMBLOB NULL');
        }

        if (DB::getDriverName() === 'mysql' && ! str_contains(strtolower((string) DB::selectOne('select version() v')->v), 'mariadb')) {
            DB::statement('ALTER TABLE search_docs ADD FULLTEXT ft_body (body) WITH PARSER ngram');
        }
    }

    public function down(): void
    {
        foreach (['search_terms', 'search_grams', 'search_docs', 'video_stats', 'daily_counters', 'user_selections', 'votes', 'revisions', 'tracks', 'fingerprint_index', 'fingerprints', 'video_identifiers', 'videos', 'blobs'] as $table) {
            Schema::dropIfExists($table);
        }
    }
};
