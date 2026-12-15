<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('search_docs', function (Blueprint $t) {
            $t->unique(['video_id', 'kind', 'language']);   // one document per (video, track kind, language); kind 0 = title
        });
        if (DB::getDriverName() === 'pgsql') {
            // pg_trgm is a trusted extension: the database owner may create it. Trigram GIN gives fuzzy matching that
            // also works for Persian text.
            DB::statement('CREATE EXTENSION IF NOT EXISTS pg_trgm');
            DB::statement('CREATE INDEX search_docs_body_trgm ON search_docs USING gin (body gin_trgm_ops)');
        }
    }

    public function down(): void
    {
        if (DB::getDriverName() === 'pgsql') {
            DB::statement('DROP INDEX IF EXISTS search_docs_body_trgm');
        }
        Schema::table('search_docs', function (Blueprint $t) {
            $t->dropUnique(['video_id', 'kind', 'language']);
        });
    }
};
