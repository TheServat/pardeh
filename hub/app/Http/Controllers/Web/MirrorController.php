<?php

namespace App\Http\Controllers\Web;

use App\Http\Controllers\Controller;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Symfony\Component\HttpFoundation\StreamedResponse;

/** Serves a mirrored release file (already verified against its SHA256 when it was stored). */
class MirrorController extends Controller
{
    public function show(int $asset, string $name): StreamedResponse
    {
        $row = DB::table('release_assets')->where('id', $asset)->where('visible', true)->whereNotNull('mirror_path')->first();
        abort_if($row === null || $row->name !== $name, 404);
        $disk = Storage::disk('local');
        abort_unless($disk->exists($row->mirror_path), 404);

        return $disk->download($row->mirror_path, $row->name, ['Cache-Control' => 'public, max-age=86400, immutable', 'X-Content-Type-Options' => 'nosniff']);
    }
}
