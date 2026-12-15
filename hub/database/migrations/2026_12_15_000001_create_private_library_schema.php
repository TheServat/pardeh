<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // Library bookkeeping lives next to the sync counter: the same row lock serialises every private write of a user,
        // so server_seq stays strictly monotonic across sync records and the private library.
        Schema::table('sync_counters', function (Blueprint $t) {
            $t->unsignedBigInteger('library_bytes')->default(0);
            $t->unsignedBigInteger('library_compacted_seq')->default(0);
        });

        // One row per (user, YouTube video): metadata for the phone's "my videos" list. Last writer wins by (hlc, device_id).
        Schema::create('private_videos', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('yt_id', 20);
            $t->string('hlc', 24);
            $t->string('device_id', 40);
            $t->boolean('deleted')->default(false);
            $t->string('title', 300)->nullable();
            $t->string('channel', 150)->nullable();
            $t->unsignedInteger('duration_s')->nullable();
            $t->string('thumbnail_url', 300)->nullable();
            $t->text('languages')->nullable();      // JSON list
            $t->text('active')->nullable();         // JSON object lang -> track_id
            $t->double('position_s')->nullable();
            $t->boolean('watched')->nullable();
            $t->unsignedBigInteger('server_seq');
            $t->timestamp('updated_at')->useCurrent();
            $t->unique(['user_id', 'yt_id']);
            $t->index(['user_id', 'server_seq']);
            $t->index(['deleted', 'updated_at']);
        });

        // One row per (user, video, language, track id). Content is gzip(canonical WebVTT); a tombstone has none.
        Schema::create('private_tracks', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('yt_id', 20);
            $t->string('lang', 12);
            $t->string('track_id', 40);
            $t->string('hlc', 24);
            $t->string('device_id', 40);
            $t->boolean('deleted')->default(false);
            $t->binary('content')->nullable();
            $t->string('content_hash', 64)->nullable();
            $t->unsignedInteger('size')->default(0);
            $t->text('meta')->nullable();          // JSON object
            $t->unsignedBigInteger('server_seq');
            $t->timestamp('updated_at')->useCurrent();
            $t->unique(['user_id', 'yt_id', 'lang', 'track_id']);
            $t->index(['user_id', 'yt_id']);
            $t->index(['user_id', 'server_seq']);
            $t->index(['deleted', 'updated_at']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('private_tracks');
        Schema::dropIfExists('private_videos');
        Schema::table('sync_counters', function (Blueprint $t) {
            $t->dropColumn(['library_bytes', 'library_compacted_seq']);
        });
    }
};
