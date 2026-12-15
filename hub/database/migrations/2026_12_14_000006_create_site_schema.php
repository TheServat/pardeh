<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', function (Blueprint $t) {
            $t->text('totp_secret')->nullable();               // encrypted with the app key
            $t->timestamp('totp_confirmed_at')->nullable();
        });

        // Site-wide settings (feature flags, captcha, SEO defaults, ...), one JSON value per key.
        Schema::create('site_settings', function (Blueprint $t) {
            $t->string('key', 80)->primary();
            $t->json('value');
            $t->foreignId('updated_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('updated_at')->useCurrent();
        });

        // CMS content with a draft and a published copy; both are {"fa": {...}, "en": {...}}.
        Schema::create('cms_entries', function (Blueprint $t) {
            $t->string('key', 60)->primary();
            $t->json('draft')->nullable();
            $t->json('published')->nullable();
            $t->timestamp('published_at')->nullable();
            $t->foreignId('updated_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('updated_at')->useCurrent();
        });

        // Uploaded images. Variants (responsive WebP/AVIF) live in the content-addressed blob store.
        Schema::create('media', function (Blueprint $t) {
            $t->id();
            $t->string('name', 120);
            $t->json('alt');                                     // {"fa": "...", "en": "..."}
            $t->unsignedSmallInteger('width');
            $t->unsignedSmallInteger('height');
            $t->json('variants');                                // [{w, h, format, sha, size}]
            $t->foreignId('created_by')->nullable()->constrained('users')->nullOnDelete();
            $t->timestamp('created_at')->useCurrent();
        });

        Schema::create('releases', function (Blueprint $t) {
            $t->id();
            $t->string('tag', 60)->unique();
            $t->string('version', 40);
            $t->string('name', 200)->nullable();
            $t->text('body')->nullable();
            $t->boolean('prerelease')->default(false);
            $t->boolean('pinned')->default(false);               // an admin pin wins over "latest"
            $t->boolean('hidden')->default(false);
            $t->string('source', 10)->default('github');         // github | manual
            $t->timestamp('published_at')->nullable();
            $t->timestamp('synced_at')->nullable();
            $t->index(['hidden', 'published_at']);
        });

        Schema::create('release_assets', function (Blueprint $t) {
            $t->id();
            $t->foreignId('release_id')->constrained()->cascadeOnDelete();
            $t->string('name', 200);
            $t->unsignedBigInteger('size')->default(0);
            $t->string('sha256', 64)->nullable();
            $t->string('url', 600);
            $t->string('platform', 10);                           // windows | macos | linux | android
            $t->string('arch', 10);                               // x64 | arm64 | universal
            $t->string('kind', 10);                               // exe | msi | dmg | appimage | deb | rpm | apk
            $t->boolean('visible')->default(true);
            $t->boolean('mirror')->default(false);                // mirror this asset to Hub storage
            $t->string('mirror_path', 300)->nullable();           // set once mirrored and verified
            $t->unique(['release_id', 'name']);
        });

        // Kelid captcha PdoStore schema (atomic get-and-delete is done with DELETE ... RETURNING / a transaction).
        Schema::create('kelid_kv', function (Blueprint $t) {
            $t->string('k', 255)->primary();
            $t->text('v');
            $t->smallInteger('kind')->default(0);
            $t->bigInteger('expires_at');
            $t->index('expires_at', 'kelid_kv_expires');
        });
    }

    public function down(): void
    {
        foreach (['kelid_kv', 'release_assets', 'releases', 'media', 'cms_entries', 'site_settings'] as $table) {
            Schema::dropIfExists($table);
        }
        Schema::table('users', function (Blueprint $t) {
            $t->dropColumn(['totp_secret', 'totp_confirmed_at']);
        });
    }
};
