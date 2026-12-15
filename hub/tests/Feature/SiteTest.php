<?php

namespace Tests\Feature;

use App\Domain\Releases\AssetMatcher;
use App\Domain\Site\Cms;
use App\Domain\Site\Settings;
use App\Domain\Site\Totp;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use InvalidArgumentException;
use Tests\TestCase;

class SiteTest extends TestCase
{
    use RefreshDatabase;

    /** @return list<array<string, mixed>> */
    private function jsonLd(string $html): array
    {
        preg_match_all('#<script type="application/ld\+json">(.*?)</script>#s', $html, $m);

        return array_map(fn ($j) => json_decode($j, true, 512, JSON_THROW_ON_ERROR), $m[1]);
    }

    public function test_landing_in_both_languages_has_seo_tags_and_no_cookies(): void
    {
        $fa = $this->get('/')->assertOk();
        $fa->assertSee('dir="rtl"', false)->assertSee('hreflang="en" href="http://localhost/en/"', false)->assertSee('hreflang="x-default"', false);
        $this->assertSame([], $fa->headers->getCookies(), 'public pages must be cookie-free so they can be cached');
        $this->assertStringContainsString('public', (string) $fa->headers->get('Cache-Control'));
        $this->assertNotNull($fa->headers->get('ETag'));
        $types = array_column($this->jsonLd($fa->getContent()), '@type');
        $this->assertEqualsCanonicalizing(['SoftwareApplication', 'Organization', 'WebSite', 'FAQPage'], $types);

        $en = $this->get('/en/')->assertOk();
        $en->assertSee('dir="ltr"', false)->assertSee('<link rel="canonical" href="http://localhost/en/">', false);
        $this->assertStringNotContainsString('unsafe-inline', (string) $en->headers->get('Content-Security-Policy'));
    }

    public function test_download_page_lists_release_files_and_breadcrumbs(): void
    {
        $id = DB::table('releases')->insertGetId(['tag' => 'v1.2.0', 'version' => '1.2.0', 'name' => 'v1.2.0', 'prerelease' => false, 'source' => 'github', 'published_at' => now(), 'synced_at' => now()]);
        DB::table('release_assets')->insert(['release_id' => $id, 'name' => 'Pisheyar_1.2.0_x64-setup.exe', 'size' => 5242880, 'sha256' => str_repeat('a', 64), 'url' => 'https://github.com/x/y/releases/download/v1.2.0/Pisheyar_1.2.0_x64-setup.exe', 'platform' => 'windows', 'arch' => 'x64', 'kind' => 'exe', 'visible' => true]);
        $page = $this->get('/download')->assertOk()->assertSee('Pisheyar_1.2.0_x64-setup.exe')->assertSee(str_repeat('a', 64))->assertSee('5 MB');
        $this->assertSame('BreadcrumbList', $this->jsonLd($page->getContent())[0]['@type']);
        $this->get('/')->assertSee('"softwareVersion":"1.2.0"', false);
    }

    public function test_robots_sitemap_and_llms(): void
    {
        $robots = $this->get('/robots.txt')->assertOk()->getContent();
        foreach (['GPTBot', 'ClaudeBot', 'PerplexityBot', 'Google-Extended', 'Disallow: /admin', 'Sitemap: http://localhost/sitemap.xml'] as $needle) {
            $this->assertStringContainsString($needle, $robots);
        }
        $xml = simplexml_load_string($this->get('/sitemap.xml')->assertOk()->getContent());
        $this->assertNotFalse($xml);
        $this->assertCount(10, $xml->url);   // landing, download, community, its leaderboard and the learn index, in two languages (no content yet)
        $this->assertStringContainsString('hreflang="x-default"', (string) $this->get('/sitemap.xml')->getContent());
        $this->get('/llms.txt')->assertOk()->assertSee('# Pisheyar')->assertSee('http://localhost/en/download');
    }

    public function test_cms_draft_publish_changes_the_page_and_rejects_bad_shapes(): void
    {
        $this->get('/')->assertSee('زیرنویس دوزبانه یاد بگیرید.');
        $s = Cms::defaults('fa');
        $s['h1a'] = 'عنوان تازه';
        Cms::saveDraft('fa', $s, null);
        $this->get('/')->assertDontSee('عنوان تازه');
        Cms::publish('fa', null);
        $this->get('/')->assertSee('عنوان تازه');
        $this->assertSame(1, DB::table('audit_log')->where('action', 'cms.publish')->count());

        $this->expectException(InvalidArgumentException::class);
        $s['features'] = [['x']];
        Cms::saveDraft('fa', $s, null);
    }

    public function test_settings_defaults_and_overrides_bust_the_cache(): void
    {
        $this->assertSame('Pisheyar', Settings::get('site.name'));
        Settings::set('site.name', 'Pisheyar Hub');
        $this->assertSame('Pisheyar Hub', Settings::get('site.name'));
    }

    public function test_release_asset_names_are_classified(): void
    {
        $cases = [
            'Pisheyar_1.0.0_x64-setup.exe' => ['windows', 'x64', 'exe'], 'Pisheyar_1.0.0_x64_en-US.msi' => ['windows', 'x64', 'msi'],
            'Pisheyar_1.0.0_aarch64.dmg' => ['macos', 'arm64', 'dmg'], 'Pisheyar_1.0.0_x64.dmg' => ['macos', 'x64', 'dmg'],
            'Pisheyar_1.0.0_amd64.AppImage' => ['linux', 'x64', 'appimage'], 'Pisheyar_1.0.0_amd64.deb' => ['linux', 'x64', 'deb'],
            'Pisheyar-1.0.0-1.x86_64.rpm' => ['linux', 'x64', 'rpm'], 'Pisheyar_1.0.0_universal.apk' => ['android', 'universal', 'apk'],
        ];
        foreach ($cases as $name => [$platform, $arch, $kind]) {
            $this->assertSame(['platform' => $platform, 'arch' => $arch, 'kind' => $kind], AssetMatcher::match($name), $name);
        }
        foreach (['Pisheyar_1.0.0_x64-setup.exe.sig', 'SHA256SUMS.txt', 'latest.json', 'Pisheyar.app.tar.gz', 'other_x64.exe'] as $ignored) {
            $this->assertNull(AssetMatcher::match($ignored), $ignored);
        }
    }

    public function test_totp_matches_rfc6238_vectors(): void
    {
        $secret = Totp::encode('12345678901234567890');
        $this->assertTrue(Totp::verify($secret, '287082', 59));
        $this->assertFalse(Totp::verify($secret, '000000', 59));
    }
}
