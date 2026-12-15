<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/** Usernames and avatars. Every column is nullable: existing accounts are asked to choose at their next sign-in. */
return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', function (Blueprint $table) {
            $table->string('username', 20)->nullable();                  // as typed, for display
            $table->string('username_key', 20)->nullable()->unique();    // lowercase, separators removed, lookalikes collapsed: the uniqueness key
            $table->timestamp('username_changed_at')->nullable();
            $table->string('avatar_kind', 8)->nullable();                // preset | upload (null: generated initials)
            $table->string('avatar_preset', 4)->nullable();
            $table->string('avatar_bg', 7)->nullable();
            $table->string('avatar_file', 40)->nullable();               // random name of the stored WebP
            $table->string('avatar_status', 10)->nullable();             // pending | approved | rejected (uploads)
            $table->unsignedInteger('avatar_version')->default(0);       // bumps the avatar URL so long caches never serve a stale image
        });

        // A name given up stays reserved for its old owner for 30 days.
        Schema::create('username_reservations', function (Blueprint $table) {
            $table->string('username_key', 20)->primary();
            $table->unsignedBigInteger('user_id');
            $table->timestamp('until')->index();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('username_reservations');
        Schema::table('users', function (Blueprint $table) {
            $table->dropUnique(['username_key']);
            $table->dropColumn(['username', 'username_key', 'username_changed_at', 'avatar_kind', 'avatar_preset', 'avatar_bg', 'avatar_file', 'avatar_status', 'avatar_version']);
        });
    }
};
