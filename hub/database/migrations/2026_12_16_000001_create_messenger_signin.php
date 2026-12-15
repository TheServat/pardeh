<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * Telegram and Bale sign-in. Existing rows and constraints stay as they are: email only becomes nullable (a unique
 * index still allows many NULLs on PostgreSQL, MySQL and SQLite), and the new columns and tables are additive.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', function (Blueprint $table) {
            $table->string('email', 190)->nullable()->change();
            $table->string('phone', 20)->nullable()->unique();          // E.164, verified by a messenger
            $table->timestamp('phone_verified_at')->nullable();
        });

        // One row per (messenger, messenger user). A user has at most one identity per messenger.
        Schema::create('user_identities', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->constrained()->cascadeOnDelete();
            $table->string('provider', 12);
            $table->string('provider_user_id', 64);
            $table->timestamp('created_at')->useCurrent();
            $table->timestamp('last_used_at')->nullable();
            $table->unique(['provider', 'provider_user_id']);
            $table->unique(['user_id', 'provider']);
        });

        // Short-lived sign-in requests of the bot flow (Bale). The nonce is stored only as a hash.
        Schema::create('messenger_logins', function (Blueprint $table) {
            $table->id();
            $table->char('nonce_hash', 64)->unique();
            $table->char('browser_hash', 64);                            // binds the request to the browser session that made it
            $table->string('provider', 12);
            $table->string('mode', 5);                                   // login | link
            $table->unsignedBigInteger('link_user_id')->nullable();      // the signed-in user of a link request
            $table->string('state', 16)->default('pending');             // pending | awaiting_contact | awaiting_confirm | confirmed | failed | cancelled | consumed
            $table->string('provider_user_id', 64)->nullable();
            $table->string('chat_id', 64)->nullable();
            $table->string('locale', 2)->default('fa');
            $table->string('client_label', 120)->default('');
            $table->string('phone', 20)->nullable();                     // cleared as soon as the request is decided
            $table->unsignedBigInteger('user_id')->nullable();           // the account the confirmed request signs into
            $table->string('error', 24)->nullable();
            $table->timestamp('expires_at')->index();
            $table->timestamp('created_at')->useCurrent();
            $table->index(['provider', 'provider_user_id']);
        });

        // At-least-once webhook/getUpdates delivery: an update is applied once.
        Schema::create('messenger_updates', function (Blueprint $table) {
            $table->string('provider', 12);
            $table->unsignedBigInteger('update_id');
            $table->timestamp('created_at')->useCurrent()->index();
            $table->primary(['provider', 'update_id']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('messenger_updates');
        Schema::dropIfExists('messenger_logins');
        Schema::dropIfExists('user_identities');
        Schema::table('users', function (Blueprint $table) {
            $table->dropUnique(['phone']);
            $table->dropColumn(['phone', 'phone_verified_at']);
        });
    }
};
