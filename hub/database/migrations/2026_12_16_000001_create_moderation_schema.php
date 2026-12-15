<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // Admin-editable term lists (layer 1). Every edit bumps the rules version in site_settings and is audit-logged.
        Schema::create('moderation_terms', function (Blueprint $t) {
            $t->id();
            $t->string('category', 16);                         // adult | political | irrelevant
            $t->string('lang', 3)->default('any');              // fa | en | any (informational; matching is script-agnostic)
            $t->string('term', 120);
            $t->unsignedTinyInteger('weight')->default(2);      // 1 weak, 2 normal, 3 strong
            $t->boolean('enabled')->default(true);
            $t->foreignId('created_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamps();
            $t->unique(['category', 'term']);
        });

        // The last scan of each public item: a result is only valid for this content hash and rules signature.
        Schema::create('moderation_scans', function (Blueprint $t) {
            $t->string('subject_type', 12);                     // video | revision | playlist | profile (never private library data)
            $t->unsignedBigInteger('subject_id');
            $t->string('content_hash', 64);
            $t->string('signature', 80);
            $t->timestamp('scanned_at')->useCurrent();
            $t->primary(['subject_type', 'subject_id']);
            $t->index('signature');
        });

        Schema::create('moderation_flags', function (Blueprint $t) {
            $t->id();
            $t->string('subject_type', 12);
            $t->unsignedBigInteger('subject_id');
            $t->string('content_hash', 64);
            $t->unsignedInteger('rules_version')->default(0);
            $t->string('category', 16);                         // adult | political | irrelevant | abuse
            $t->float('score');                                 // 0..1
            $t->string('source', 12);                           // terms | openai | llm | youtube
            $t->string('model', 80)->nullable();                // provider model or term-list version
            $t->json('evidence')->nullable();
            $t->string('status', 12)->default('open');          // open | confirmed | dismissed | auto_hidden
            $t->unsignedInteger('version')->default(1);         // optimistic check for two moderators on one flag
            $t->foreignId('handled_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('handled_at')->nullable();
            $t->string('note', 200)->nullable();
            $t->timestamps();
            // One flag per item, content version, category and source: re-scans never create a second one.
            $t->unique(['subject_type', 'subject_id', 'category', 'source', 'content_hash'], 'flags_idempotent');
            $t->index(['status', 'score']);
            $t->index(['subject_type', 'subject_id']);
        });

        // Daily call counter per external provider (budget cap), incremented atomically.
        Schema::create('moderation_usage', function (Blueprint $t) {
            $t->date('day');
            $t->string('provider', 12);
            $t->unsignedInteger('calls')->default(0);
            $t->primary(['day', 'provider']);
        });

        // A contributor's public profile hidden by staff (kept apart from the users table).
        Schema::create('hidden_profiles', function (Blueprint $t) {
            $t->foreignId('user_id')->primary()->constrained()->cascadeOnDelete();
            $t->timestamp('hidden_at')->useCurrent();
            $t->foreignId('hidden_by')->nullable()->constrained('users')->nullOnDelete();
        });

        // Reports: profiles as a target, anonymous reporters (deduplicated by a hash of the address), repeat counter.
        Schema::table('reports', function (Blueprint $t) {
            $t->unsignedBigInteger('profile_id')->default(0);
            $t->unsignedBigInteger('comment_id')->default(0);
            $t->unsignedBigInteger('roadmap_id')->default(0);
            $t->string('ip_hash', 64)->nullable();
            $t->unsignedInteger('repeats')->default(0);
            $t->dropUnique('reports_one_per_user_target');
        });
        Schema::table('reports', function (Blueprint $t) {
            $t->unique(['user_id', 'revision_id', 'video_id', 'playlist_id', 'profile_id', 'comment_id', 'roadmap_id'], 'reports_one_per_user_item');
            $t->unique(['ip_hash', 'revision_id', 'video_id', 'playlist_id', 'profile_id', 'comment_id', 'roadmap_id'], 'reports_one_per_ip_item');
        });

        $now = now();
        $rows = [];
        foreach ((array) require database_path('seeds/moderation_terms.php') as [$category, $lang, $weight, $terms]) {
            foreach ($terms as $term) {
                $rows[] = ['category' => $category, 'lang' => $lang, 'term' => $term, 'weight' => $weight, 'enabled' => true, 'created_at' => $now, 'updated_at' => $now];
            }
        }
        DB::table('moderation_terms')->insertOrIgnore($rows);
    }

    public function down(): void
    {
        Schema::table('reports', function (Blueprint $t) {
            $t->dropUnique('reports_one_per_user_item');
            $t->dropUnique('reports_one_per_ip_item');
        });
        Schema::table('reports', function (Blueprint $t) {
            $t->dropColumn(['profile_id', 'comment_id', 'roadmap_id', 'ip_hash', 'repeats']);
            $t->unique(['user_id', 'revision_id', 'video_id', 'playlist_id'], 'reports_one_per_user_target');
        });
        foreach (['hidden_profiles', 'moderation_usage', 'moderation_flags', 'moderation_scans', 'moderation_terms'] as $table) {
            Schema::dropIfExists($table);
        }
    }
};
