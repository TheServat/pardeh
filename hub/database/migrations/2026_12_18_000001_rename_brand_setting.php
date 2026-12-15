<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /** The product is now called Pisheyar: a site name or organisation saved under the old name moves along. Idempotent (only exact old values). */
    public function up(): void
    {
        // Compared in PHP: the column is json on PostgreSQL, which has no json = text operator.
        foreach (['site.name', 'site.org_name'] as $key) {
            $row = DB::table('site_settings')->where('key', $key)->first();
            if ($row !== null && json_decode((string) $row->value, true) === 'Oly') {
                DB::table('site_settings')->where('key', $key)->update(['value' => json_encode('Pisheyar')]);
            }
        }
    }

    public function down(): void {}
};
