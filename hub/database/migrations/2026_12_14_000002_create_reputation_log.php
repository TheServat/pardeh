<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // One row per rewarded event; the unique key makes awards idempotent (no double points on retries).
        Schema::create('reputation_log', function (Blueprint $t) {
            $t->id();
            $t->foreignId('user_id')->constrained()->cascadeOnDelete();
            $t->date('day');
            $t->string('reason', 16);
            $t->unsignedBigInteger('ref_id');
            $t->unsignedBigInteger('ref2')->default(0);
            $t->smallInteger('points')->default(0);
            $t->unique(['user_id', 'reason', 'ref_id', 'ref2']);
            $t->index(['user_id', 'day']);
            $t->index(['day', 'user_id']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('reputation_log');
    }
};
