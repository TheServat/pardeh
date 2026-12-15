<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // One row per user: the monotonic server_seq source. Pushes lock it, so concurrent pushes from two devices
        // are serialised and sequence numbers are assigned without gaps or reordering.
        Schema::create('sync_counters', function (Blueprint $t) {
            $t->foreignId('user_id')->primary()->constrained()->cascadeOnDelete();
            $t->unsignedBigInteger('seq')->default(0);
            $t->unsignedBigInteger('bytes')->default(0);          // stored size of live records, for the quota
            $t->unsignedBigInteger('compacted_seq')->default(0);  // tombstones up to here were purged
        });

        Schema::create('sync_records', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->string('collection', 24);
            $t->uuid('record_id');
            $t->binary('data')->nullable();                       // gzip(JSON); null for a tombstone
            $t->string('hlc', 24);
            $t->string('device_id', 40);
            $t->boolean('deleted')->default(false);
            $t->unsignedBigInteger('server_seq');
            $t->unsignedInteger('size')->default(0);
            $t->timestamp('updated_at')->useCurrent();
            $t->unique(['user_id', 'collection', 'record_id']);
            $t->index(['user_id', 'server_seq']);
            $t->index(['deleted', 'updated_at']);                 // tombstone compaction
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('sync_records');
        Schema::dropIfExists('sync_counters');
    }
};
