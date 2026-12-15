<?php

namespace App\Http\Controllers\Web;

use App\Domain\Site\Cms;
use App\Domain\Site\Seo;
use App\Domain\Site\Settings;
use App\Http\Controllers\Controller;
use App\Social\Visibility;
use Illuminate\Http\Response;

/** robots.txt, sitemap.xml and llms.txt, generated from the same content the pages use. */
class SeoController extends Controller
{
    private const AI_BOTS = ['Googlebot', 'Bingbot', 'GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-SearchBot', 'PerplexityBot', 'Google-Extended'];

    public function robots(): Response
    {
        $disallow = ['/community/saved', '/community/notifications', '/community/report', '/admin', '/api', '/login', '/register', '/auth', '/device', '/account', '/sync', '/dl/'];
        $rules = fn (string $agent) => "User-agent: $agent\nAllow: /\n".implode('', array_map(fn ($d) => "Disallow: $d\n", $disallow));
        $text = $rules('*');
        foreach (self::AI_BOTS as $bot) {
            $text .= "\n".$rules($bot);
        }
        $extra = trim((string) Settings::get('robots.extra'));
        $text .= ($extra !== '' ? "\n$extra\n" : '')."\nSitemap: ".Seo::base()."/sitemap.xml\n";

        return $this->text($text, 'text/plain');
    }

    public function sitemap(): Response
    {
        $lastmod = Settings::version() > 0 ? now()->toDateString() : now()->toDateString();
        $xml = '<?xml version="1.0" encoding="UTF-8"?>'."\n".'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">';
        foreach (['/', '/download'] as $path) {
            $alt = '';
            foreach (Seo::alternates($path) as $code => $href) {
                $alt .= '<xhtml:link rel="alternate" hreflang="'.$code.'" href="'.e($href).'"/>';
            }
            foreach (Cms::LANGS as $lang) {
                $xml .= '<url><loc>'.e(Seo::url($lang, $path)).'</loc><lastmod>'.$lastmod.'</lastmod>'.$alt.'</url>';
            }
        }

        $xml .= $this->communityUrls();
        // Learning roadmaps: categories and published roadmaps (own catalog decides what is public).
        foreach (app(\App\Domain\Roadmaps\RoadmapCatalog::class)->sitemapPaths() as $e) {
            $alt = '';
            foreach (Seo::alternates($e['path']) as $code => $href) {
                $alt .= '<xhtml:link rel="alternate" hreflang="'.$code.'" href="'.e($href).'"/>';
            }
            foreach (Cms::LANGS as $lang) {
                $xml .= '<url><loc>'.e(Seo::url($lang, $e['path'])).'</loc><lastmod>'.$e['lastmod'].'</lastmod>'.$alt.'</url>';
            }
        }

        return $this->text($xml."</urlset>\n", 'application/xml');
    }

    /** Community pages: the two fixed pages plus the newest visible videos, playlists and contributors (hidden content is never listed). */
    private function communityUrls(): string
    {
        $limit = 5000;   // 3 kinds x 2 languages stays far below the 50,000 URLs a sitemap may hold
        $paths = [['/community', null], ['/community/leaderboard', null]];
        foreach (Visibility::revisions()->select('v.id')->selectRaw('max(r.created_at) as at')->groupBy('v.id')->orderByDesc('at')->limit($limit)->get() as $r) {
            $paths[] = ['/community/video/'.$r->id, $r->at];
        }
        foreach (Visibility::playlists()->orderByDesc('p.id')->limit($limit)->get(['p.id', 'p.updated_at']) as $p) {
            $paths[] = ['/community/playlist/'.$p->id, $p->updated_at];
        }
        foreach (Visibility::revisions()->whereNotNull('u.id')->select('u.id', 'u.username')->selectRaw('max(r.created_at) as at')->groupBy('u.id', 'u.username')->orderByDesc('at')->limit($limit)->get() as $u) {
            $paths[] = [\App\Social\Name::path((int) $u->id, $u->username), $u->at];
        }
        $xml = '';
        foreach ($paths as [$path, $at]) {
            $alt = '';
            foreach (Seo::alternates($path) as $code => $href) {
                $alt .= '<xhtml:link rel="alternate" hreflang="'.$code.'" href="'.e($href).'"/>';
            }
            $mod = $at === null ? '' : '<lastmod>'.substr((string) $at, 0, 10).'</lastmod>';
            foreach (Cms::LANGS as $lang) {
                $xml .= '<url><loc>'.e(Seo::url($lang, $path)).'</loc>'.$mod.$alt.'</url>';
            }
        }

        return $xml;
    }

    public function llms(): Response
    {
        $en = Cms::published('en');
        $features = implode("\n", array_map(fn ($f) => "- {$f[1]}: {$f[2]}", $en['features']));
        $faq = implode("\n", array_map(fn ($qa) => "- {$qa[0]} {$qa[1]}", $en['faq']));
        $custom = trim((string) Settings::get('llms.text'));
        $name = Settings::get('site.name');
        $text = "# $name\n\n> {$en['description']}\n\n".($custom !== '' ? $custom."\n\n" : '')
            ."## Features\n$features\n\n## FAQ\n$faq\n\n## Links\n- [Website (Persian)](".Seo::url('fa', '/').")\n- [Website (English)](".Seo::url('en', '/').")\n"
            .'- [Downloads]('.Seo::url('en', '/download').")\n- [Source code](".Settings::get('site.repo_url').")\n";

        return $this->text($text, 'text/plain');
    }

    private function text(string $body, string $type): Response
    {
        return response($body, 200, ['Content-Type' => $type.'; charset=utf-8']);
    }
}
