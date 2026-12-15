<?php

namespace App\Domain\Releases;

use App\Domain\Site\Settings;
use Illuminate\Support\Facades\DB;

/** Read side of the downloads page. An admin pin beats "newest"; hidden platforms and assets are filtered out. */
final class ReleaseCatalog
{
    /** @return array{version: string, tag: string, published_at: ?string, notes: ?string, assets: list<array<string, mixed>>}|null */
    public function latest(): ?array
    {
        $release = DB::table('releases')->where('hidden', false)->where('pinned', true)->first()
            ?? DB::table('releases')->where('hidden', false)->where('prerelease', false)->orderByDesc('published_at')->orderByDesc('id')->first();
        if ($release === null) {
            return null;
        }
        $platforms = (array) Settings::get('releases.platforms');
        $repoReleases = 'https://github.com/'.config('hub.github_repo').'/releases';   // links are re-checked here, whatever the table holds
        $assets = DB::table('release_assets')->where('release_id', $release->id)->where('visible', true)->orderBy('platform')->orderBy('kind')->get()
            ->filter(fn ($a) => ($platforms[$a->platform] ?? true) !== false)
            ->map(fn ($a) => [
                'id' => (int) $a->id, 'name' => $a->name, 'size' => (int) $a->size, 'sha256' => $a->sha256, 'platform' => $a->platform, 'arch' => $a->arch, 'kind' => $a->kind,
                'url' => $a->mirror_path !== null ? url('/dl/'.$a->id.'/'.rawurlencode($a->name)) : ReleaseUrl::safeOr($a->url, $repoReleases), 'github_url' => ReleaseUrl::safeOr($a->url, $repoReleases), 'mirrored' => $a->mirror_path !== null,
            ])->values()->all();

        return ['version' => $release->version, 'tag' => $release->tag, 'published_at' => $release->published_at, 'notes' => $release->body, 'assets' => $assets];
    }

    /**
     * @param  list<array<string, mixed>>  $assets
     * @return array<string, list<array<string, mixed>>> platform => assets
     */
    public static function byPlatform(array $assets): array
    {
        $out = [];
        foreach ($assets as $a) {
            $out[$a['platform']][] = $a;
        }

        return $out;
    }
}
