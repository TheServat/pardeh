<?php

namespace App\Http\Controllers\Web;

use App\Domain\Releases\DownloadCards;
use App\Domain\Releases\ReleaseCatalog;
use App\Domain\Site\Cms;
use App\Domain\Site\Seo;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use Illuminate\View\View;

/** Public marketing pages. Anonymous and cacheable: no session, no per-user content. */
class SiteController extends Controller
{
    public function landing(ReleaseCatalog $catalog, string $lang = 'fa'): View
    {
        return $this->renderLanding($catalog, $lang, Cms::published($lang));
    }

    /** @param array<string, mixed> $s */
    public function renderLanding(ReleaseCatalog $catalog, string $lang, array $s): View
    {
        $release = $catalog->latest();

        return view('landing.page', $this->shared($lang, $s, $release) + ['meta' => [
            'title' => $s['title'], 'description' => $s['description'], 'path' => '/',
            'jsonld' => Seo::landingJsonLd($lang, $s, $release),
        ]]);
    }

    public function download(ReleaseCatalog $catalog, string $lang = 'fa'): View
    {
        $s = Cms::published($lang);
        $release = $catalog->latest();
        $title = Seo::title(trans('hub.seo.download_title', [], $lang));
        $trail = [[(string) Settings::get('site.name'), Seo::url($lang, '/')], [$s['downloadTitle'], Seo::url($lang, '/download')]];

        return view('landing.download', $this->shared($lang, $s, $release) + [
            'byPlatform' => ReleaseCatalog::byPlatform($release['assets'] ?? []),
            'meta' => ['title' => $title, 'description' => trans('hub.seo.download_desc', [], $lang), 'path' => '/download', 'jsonld' => [Seo::breadcrumbs($trail)]],
        ]);
    }

    /**
     * @param  array<string, mixed>  $s
     * @param  array<string, mixed>|null  $release
     * @return array<string, mixed>
     */
    private function shared(string $lang, array $s, ?array $release): array
    {
        return ['lang' => $lang, 'p' => $lang === 'en' ? '/en' : '', 's' => $s, 'release' => $release, 'cards' => DownloadCards::build($release, $s), 'android' => DownloadCards::android($release), 'playUrl' => (string) Settings::get('site.play_url'), 'repo' => (string) Settings::get('site.repo_url')];
    }
}
