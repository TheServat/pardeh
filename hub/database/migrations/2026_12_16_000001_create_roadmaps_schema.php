<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

/** Learning roadmaps: categories (unlimited nesting), roadmaps, sections, steps, progress, synonyms and the search document. */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('roadmap_categories', function (Blueprint $t) {
            $t->id();
            $t->foreignId('parent_id')->nullable()->constrained('roadmap_categories')->restrictOnDelete();
            $t->string('slug', 120)->unique();
            $t->string('name_fa', 150);
            $t->string('name_en', 150);
            $t->text('description_fa')->nullable();
            $t->text('description_en')->nullable();
            $t->string('icon', 40)->nullable();
            $t->unsignedInteger('sort_order')->default(0);
            $t->boolean('published')->default(false);
            $t->unsignedInteger('version')->default(1);       // optimistic lock
            $t->timestamps();
            $t->index(['parent_id', 'sort_order']);
        });

        Schema::create('roadmaps', function (Blueprint $t) {
            $t->id();
            $t->foreignId('category_id')->nullable()->constrained('roadmap_categories')->nullOnDelete();
            $t->string('slug', 120)->unique();
            $t->string('title_fa', 200);
            $t->string('title_en', 200);
            $t->text('summary_fa')->nullable();
            $t->text('summary_en')->nullable();
            $t->text('description_fa')->nullable();
            $t->text('description_en')->nullable();
            $t->string('level', 16)->default('beginner');      // beginner | intermediate | advanced
            $t->unsignedSmallInteger('estimated_hours')->nullable();
            $t->string('cover_url', 500)->nullable();           // https image; falls back to the first lesson's YouTube thumbnail
            $t->json('tags')->nullable();                       // list of display tags (any language)
            $t->string('origin', 12)->default('official');      // official (Pisheyar's admin team) | community (a user's own)
            $t->string('suggested_category', 150)->nullable();  // community authors cannot create categories, only suggest one
            $t->boolean('published')->default(false);
            $t->boolean('featured')->default(false);
            $t->timestamp('hidden_at')->nullable();             // moderation: never shown publicly while set
            $t->string('hidden_reason', 300)->nullable();
            $t->foreignId('promoted_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('promoted_at')->nullable();           // community -> official; created_by (the author) is kept and credited
            $t->unsignedInteger('sort_order')->default(0);
            $t->unsignedInteger('version')->default(1);         // optimistic lock
            $t->unsignedInteger('learners_count')->default(0);  // users with at least one finished step
            $t->foreignId('created_by')->nullable()->constrained('users')->nullOnDelete();
            $t->foreignId('updated_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('published_at')->nullable();
            $t->timestamps();
            $t->index(['published', 'category_id', 'sort_order']);
            $t->index(['published', 'published_at']);
            $t->index(['created_by', 'published']);
            $t->index(['origin', 'published']);
            $t->index(['published', 'learners_count']);
        });

        Schema::create('roadmap_sections', function (Blueprint $t) {
            $t->id();
            $t->foreignId('roadmap_id')->constrained()->cascadeOnDelete();
            $t->string('title_fa', 200);
            $t->string('title_en', 200);
            $t->text('description_fa')->nullable();
            $t->text('description_en')->nullable();
            $t->unsignedInteger('sort_order')->default(0);
            $t->timestamps();
            $t->index(['roadmap_id', 'sort_order']);
        });

        Schema::create('roadmap_steps', function (Blueprint $t) {
            $t->id();
            $t->foreignId('roadmap_id')->constrained()->cascadeOnDelete();
            $t->foreignId('section_id')->constrained('roadmap_sections')->cascadeOnDelete();
            $t->unsignedInteger('sort_order')->default(0);
            $t->string('youtube_id', 11);
            $t->string('title_fa', 250)->nullable();           // curator override; falls back to the YouTube title
            $t->string('title_en', 250)->nullable();
            $t->string('yt_title', 300)->nullable();
            $t->string('yt_channel', 150)->nullable();
            $t->unsignedInteger('duration_s')->nullable();
            $t->foreignId('video_id')->nullable()->constrained('videos')->nullOnDelete();
            $t->foreignId('rev_en_id')->nullable()->constrained('revisions')->nullOnDelete();
            $t->foreignId('rev_fa_id')->nullable()->constrained('revisions')->nullOnDelete();
            $t->text('notes_fa')->nullable();
            $t->text('notes_en')->nullable();
            $t->text('practice_fa')->nullable();
            $t->text('practice_en')->nullable();
            $t->json('links')->nullable();                     // optional resources: [{label, url}] (https only)
            $t->timestamps();
            $t->index(['section_id', 'sort_order']);
            $t->index('youtube_id');
        });

        // One row per finished step; "done" flips with the client timestamp so a late offline write never beats a newer one.
        Schema::create('roadmap_progress', function (Blueprint $t) {
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->foreignId('step_id')->constrained('roadmap_steps')->cascadeOnDelete();
            $t->foreignId('roadmap_id')->constrained()->cascadeOnDelete();
            $t->boolean('done')->default(true);
            $t->unsignedBigInteger('client_ts')->default(0);   // ms since epoch, last-writer-wins
            $t->timestamps();
            $t->primary(['user_id', 'step_id']);
            $t->index(['user_id', 'roadmap_id']);
            $t->index(['roadmap_id', 'done', 'user_id']);       // distinct learner count and the leaderboard's learner list
        });

        Schema::create('roadmap_prerequisites', function (Blueprint $t) {
            $t->foreignId('roadmap_id')->constrained()->cascadeOnDelete();
            $t->foreignId('requires_id')->constrained('roadmaps')->cascadeOnDelete();
            $t->unsignedSmallInteger('sort_order')->default(0);
            $t->primary(['roadmap_id', 'requires_id']);
        });

        Schema::create('roadmap_synonyms', function (Blueprint $t) {
            $t->id();
            $t->text('terms');                                  // comma/newline separated group: "گرامر, grammar, دستور زبان"
            $t->boolean('enabled')->default(true);
            $t->timestamps();
        });

        // Denormalised, normalised text per roadmap (both languages together) used by the search.
        Schema::create('roadmap_search', function (Blueprint $t) {
            $t->foreignId('roadmap_id')->primary()->constrained()->cascadeOnDelete();
            $t->text('t_title')->default('');
            $t->text('t_tags')->default('');
            $t->text('t_summary')->default('');
            $t->text('t_desc')->default('');
            $t->text('t_steps')->default('');
            $t->text('t_fuzzy')->default('');                   // title + tags + step titles, for trigram matching
        });

        Schema::create('roadmap_tags', function (Blueprint $t) {
            $t->foreignId('roadmap_id')->constrained()->cascadeOnDelete();
            $t->string('tag', 80);                              // normalised
            $t->primary(['roadmap_id', 'tag']);
            $t->index('tag');
        });

        if (DB::getDriverName() === 'pgsql') {
            // pg_trgm is trusted (the database owner may create it); it is also created by the video search migration.
            // unaccent is NOT needed: diacritics are removed by the PHP normaliser on both index and query.
            DB::statement('CREATE EXTENSION IF NOT EXISTS pg_trgm');
            DB::statement("ALTER TABLE roadmap_search ADD COLUMN tsv tsvector GENERATED ALWAYS AS (
                setweight(to_tsvector('simple', t_title), 'A') || setweight(to_tsvector('simple', t_tags), 'B')
                || setweight(to_tsvector('simple', t_summary), 'C') || setweight(to_tsvector('simple', t_desc), 'D')) STORED");
            DB::statement("ALTER TABLE roadmap_search ADD COLUMN tsv_steps tsvector GENERATED ALWAYS AS (to_tsvector('simple', t_steps)) STORED");
            DB::statement('CREATE INDEX roadmap_search_tsv ON roadmap_search USING gin (tsv)');
            DB::statement('CREATE INDEX roadmap_search_tsv_steps ON roadmap_search USING gin (tsv_steps)');
            DB::statement('CREATE INDEX roadmap_search_fuzzy ON roadmap_search USING gin (t_fuzzy gin_trgm_ops)');
        }
    }

    public function down(): void
    {
        foreach (['roadmap_prerequisites', 'roadmap_tags', 'roadmap_search', 'roadmap_synonyms', 'roadmap_progress', 'roadmap_steps', 'roadmap_sections', 'roadmaps', 'roadmap_categories'] as $table) {
            Schema::dropIfExists($table);
        }
    }
};
