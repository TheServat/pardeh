<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // Device login: the app shows `user_code`, the user approves it on the website, the app polls with `device_code`.
        Schema::create('device_codes', function (Blueprint $t) {
            $t->id();
            $t->string('device_code_hash', 64)->unique();     // sha256; the plain code is only ever held by the app
            $t->string('user_code', 9)->unique();
            $t->string('name', 80);
            $t->string('platform', 20);
            $t->foreignId('user_id')->nullable()->constrained()->cascadeOnDelete();
            $t->timestamp('approved_at')->nullable();
            $t->timestamp('denied_at')->nullable();
            $t->timestamp('consumed_at')->nullable();
            $t->timestamp('last_polled_at')->nullable();
            $t->timestamp('expires_at');
            $t->index('expires_at');
        });

        Schema::create('devices', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->unsignedBigInteger('token_id')->nullable()->index();   // personal_access_tokens.id, null once revoked
            $t->string('name', 80);
            $t->string('platform', 20);
            $t->timestamp('last_sync_at')->nullable();
            $t->timestamp('revoked_at')->nullable();
            $t->timestamps();
            $t->index('user_id');
        });

        // Idempotency-Key replay store for write endpoints (retries, double submits).
        Schema::create('idempotency_keys', function (Blueprint $t) {
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('key', 64);
            $t->string('request_hash', 64);
            $t->unsignedSmallInteger('status')->nullable();    // null while the first request is still running
            $t->text('body')->nullable();
            $t->timestamp('created_at')->useCurrent();
            $t->primary(['user_id', 'key']);
            $t->index('created_at');
        });

        Schema::create('playlists', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('title', 200);
            $t->string('description', 1000)->nullable();
            $t->unsignedSmallInteger('items_count')->default(0);
            $t->unsignedInteger('imports')->default(0);
            $t->timestamp('hidden_at')->nullable();
            $t->timestamps();
            $t->index(['hidden_at', 'id']);
            $t->index(['user_id', 'id']);
        });

        Schema::create('playlist_items', function (Blueprint $t) {
            $t->unsignedBigInteger('playlist_id');
            $t->unsignedSmallInteger('position');
            $t->string('title', 300);
            $t->string('url', 600)->nullable();                // as the publisher knew it
            $t->unsignedBigInteger('video_id')->nullable();    // resolved when the video is known to the Hub
            $t->primary(['playlist_id', 'position']);
            $t->foreign('playlist_id')->references('id')->on('playlists')->cascadeOnDelete();
        });

        Schema::create('reports', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->nullable()->constrained()->nullOnDelete();
            $t->unsignedBigInteger('revision_id')->default(0);   // 0 = not about a revision (keeps the unique key effective)
            $t->unsignedBigInteger('video_id')->default(0);
            $t->unsignedBigInteger('playlist_id')->default(0);
            $t->string('reason', 30);                          // spam | offensive | wrong | copyright | other
            $t->string('note', 500)->nullable();
            $t->string('status', 10)->default('open');         // open | actioned | dismissed
            $t->foreignId('handled_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamps();
            $t->index(['status', 'id']);
            $t->unique(['user_id', 'revision_id', 'video_id', 'playlist_id'], 'reports_one_per_user_target');
        });

        Schema::create('audit_log', function (Blueprint $t) {
            $t->id();
            $t->foreignId('actor_id')->nullable()->constrained('users')->nullOnDelete();
            $t->string('action', 40);
            $t->string('subject_type', 30);
            $t->string('subject_id', 64);
            $t->json('before')->nullable();
            $t->json('after')->nullable();
            $t->string('note', 500)->nullable();
            $t->string('ip', 45)->nullable();
            $t->timestamp('created_at')->useCurrent();
            $t->index(['subject_type', 'subject_id']);
            $t->index('actor_id');
            $t->index('created_at');
        });
    }

    public function down(): void
    {
        foreach (['audit_log', 'reports', 'playlist_items', 'playlists', 'idempotency_keys', 'devices', 'device_codes'] as $table) {
            Schema::dropIfExists($table);
        }
    }
};
