<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('votes', fn (Blueprint $t) => $t->index('updated_at'));   // the weekly ranking reads recent votes

        // Likes and saves: one row per user, kind and subject (the primary key makes toggles idempotent).
        Schema::create('social_marks', function (Blueprint $t) {
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('kind', 6);                               // like | save
            $t->string('subject_type', 16);
            $t->unsignedBigInteger('subject_id');
            $t->timestamp('created_at')->useCurrent();
            $t->primary(['user_id', 'kind', 'subject_type', 'subject_id']);
            $t->index(['subject_type', 'subject_id', 'kind']);
            $t->index(['user_id', 'kind', 'created_at']);
            $t->index('created_at');
        });

        // Denormalised counts, changed in the same transaction as the row that causes them.
        Schema::create('social_counters', function (Blueprint $t) {
            $t->string('subject_type', 16);
            $t->unsignedBigInteger('subject_id');
            $t->unsignedInteger('likes')->default(0);
            $t->unsignedInteger('saves')->default(0);
            $t->unsignedInteger('comments')->default(0);
            $t->unsignedInteger('followers')->default(0);
            $t->unsignedInteger('following')->default(0);        // only for subject_type = profile
            $t->primary(['subject_type', 'subject_id']);
        });

        Schema::create('social_comments', function (Blueprint $t) {
            $t->id();
            $t->string('subject_type', 16);
            $t->unsignedBigInteger('subject_id');
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->unsignedBigInteger('parent_id')->nullable()->index();   // one level of replies
            $t->text('body');
            $t->timestamp('hidden_at')->nullable();                     // moderation
            $t->timestamp('edited_at')->nullable();
            $t->timestamp('deleted_at')->nullable();                    // by the author
            $t->timestamp('created_at')->useCurrent();
            $t->index(['subject_type', 'subject_id', 'id']);
            $t->index(['user_id', 'id']);
            $t->index(['subject_type', 'created_at']);                 // "top this week" scans recent comments of one kind
        });

        Schema::create('social_follows', function (Blueprint $t) {
            $t->foreignId('follower_id')->constrained('users')->cascadeOnDelete();
            $t->foreignId('followee_id')->constrained('users')->cascadeOnDelete();
            $t->timestamp('created_at')->useCurrent();
            $t->primary(['follower_id', 'followee_id']);
            // Keyset-paginated follower and following lists, newest first, and the feed's "following" subquery.
            $t->index(['followee_id', 'created_at', 'follower_id'], 'follows_by_followee');
            $t->index(['follower_id', 'created_at', 'followee_id'], 'follows_by_follower');
        });

        Schema::create('social_notifications', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('type', 10);                                     // reply | comment | follow | like
            $t->foreignId('actor_id')->constrained('users')->cascadeOnDelete();
            $t->string('subject_type', 16);
            $t->unsignedBigInteger('subject_id');
            $t->timestamp('created_at')->useCurrent();
            $t->timestamp('read_at')->nullable();
            $t->unique(['user_id', 'type', 'actor_id', 'subject_type', 'subject_id'], 'notifications_one_per_event');
            $t->index(['user_id', 'read_at']);                          // unread badge
            $t->index(['user_id', 'created_at']);                       // the bell list, newest first
        });

        Schema::create('social_profiles', function (Blueprint $t) {
            $t->foreignId('user_id')->primary()->constrained()->cascadeOnDelete();
            $t->string('bio', 300)->nullable();
            $t->timestamp('updated_at')->nullable();
        });

        // Leaderboard ledger: one row per earned point event, written live and rebuilt idempotently from the source tables.
        Schema::create('social_points', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('grp', 10);                                      // subtitle | stars | roadmap (the breakdown shown to people)
            $t->string('kind', 16);                                     // revision | summary | fork | star | like | roadmap_* ...
            $t->unsignedBigInteger('ref_id');                           // the revision, roadmap, ...
            $t->unsignedBigInteger('ref2')->default(0);                 // who caused it (voter), when relevant
            $t->unsignedBigInteger('video_id')->default(0);             // farming cap key for subtitles
            $t->unsignedBigInteger('revision_id')->default(0);          // hidden or deleted revision: points vanish at read time
            $t->date('day');                                            // Tehran calendar day
            $t->unsignedSmallInteger('pts');
            $t->unique(['user_id', 'kind', 'ref_id', 'ref2'], 'points_one_per_event');
            $t->index(['day', 'user_id']);
            $t->index('revision_id');
        });

        // Aggregated leaderboard per period, rebuilt by `social:aggregate`; pages read only this table.
        Schema::create('social_leaderboard', function (Blueprint $t) {
            $t->string('period', 6);                                    // day | week | month | all
            $t->date('period_start');
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->unsignedInteger('points');
            $t->unsignedInteger('subtitle_pts')->default(0);
            $t->unsignedInteger('roadmap_pts')->default(0);
            $t->unsignedInteger('stars_pts')->default(0);
            $t->unsignedInteger('rank');
            $t->primary(['period', 'period_start', 'user_id']);
            $t->index(['period', 'period_start', 'rank']);
        });
    }

    public function down(): void
    {
        Schema::table('votes', fn (Blueprint $t) => $t->dropIndex('votes_updated_at_index'));
        foreach (['social_leaderboard', 'social_points', 'social_profiles', 'social_notifications', 'social_follows', 'social_comments', 'social_counters', 'social_marks'] as $table) {
            Schema::dropIfExists($table);
        }
    }
};
