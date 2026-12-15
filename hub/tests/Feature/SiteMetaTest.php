<?php

namespace Tests\Feature;

use App\Domain\Releases\AssetMatcher;
use App\Domain\Releases\DownloadCards;
use App\Domain\Roadmaps\CategoryBuilder;
use App\Domain\Site\Cms;
use App\Domain\Site\Seo;
use App\Domain\Site\Settings;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Tests\Support\RoadmapFixtures;
use Tests\TestCase;

/** Titles and meta tags of every public page, the Android section and the states of its APK button. */
class SiteMetaTest extends TestCase
{
    use RefreshDatabase, RoadmapFixtures;

    /** @return array{title: string, desc: string} */
    private function meta(string $url, string $expectCanonical = ''): array
    {
        $html = (string) $this->get($url)->assertOk()->getContent();
        preg_match('#<title>(.*?)</title>#su', $html, $t);
        $title = html_entity_decode($t[1] ?? '', ENT_QUOTES);
        $tag = function (string $attr, string $name) use ($html): string {
            preg_match('#<meta '.$attr.'="'.preg_quote($name, '#').'" content="(.*?)">#su', $html, $m);

            return html_entity_decode($m[1] ?? '', ENT_QUOTES);
        };
        $desc = $tag('name', 'description');
        $this->assertNotSame('', $title, $url);
        $this->assertNotSame('', $desc, $url);
        $this->assertStringEndsWith(str_starts_with($url, '/en') ? ' · Pisheyar' : ' · پیشه‌یار', $title, $url);   // one house pattern: Latin brand on English pages, Persian on Persian ones
        $this->assertLessThanOrEqual(160, mb_strlen($desc), $url);
        // Social tags stay in step with the page's own title and description.
        $this->assertSame($title, $tag('property', 'og:title'), $url);
        $this->assertSame($desc, $tag('property', 'og:description'), $url);
        $this->assertSame($title, $tag('name', 'twitter:title'), $url);
        $this->assertSame($desc, $tag('name', 'twitter:description'), $url);
        $this->assertSame('summary_large_image', $tag('name', 'twitter:card'), $url);
        $this->assertStringNotContainsString('اُلی', $html, $url);
        $this->assertStringNotContainsString('اولی', $title.$desc, $url);
        if ($expectCanonical !== '') {
            $this->assertStringContainsString('<link rel="canonical" href="'.$expectCanonical.'">', $html, $url);
        }

        return ['title' => $title, 'desc' => $desc];
    }

    public function test_home_and_download_titles_cover_any_subject(): void
    {
        $fa = $this->meta('/', 'http://localhost/');
        $en = $this->meta('/en/', 'http://localhost/en/');
        $this->assertSame('Learn anything from videos with dual subtitles · Pisheyar', $en['title']);
        $this->assertStringContainsString('هر موضوعی', $fa['title']);
        $this->assertStringNotContainsString('انگلیسی یاد', $fa['title'].$en['title']);   // no longer narrowed to English learning
        foreach (['roadmaps', 'leaderboard', 'community subtitles', 'word lookup'] as $word) {
            $this->assertStringContainsString($word, strtolower($en['desc']));
        }
        $this->assertSame('Download for Windows, macOS, Linux and Android · Pisheyar', $this->meta('/en/download', 'http://localhost/en/download')['title']);
        $this->assertStringEndsWith('· پیشه‌یار', $this->meta('/download', 'http://localhost/download')['title']);
        $page = (string) $this->get('/en/')->getContent();
        foreach (['fa' => 'http://localhost/', 'en' => 'http://localhost/en/', 'x-default' => 'http://localhost/'] as $code => $href) {
            $this->assertStringContainsString('hreflang="'.$code.'" href="'.$href.'"', $page);
        }
    }

    public function test_learn_and_community_pages_follow_the_title_pattern(): void
    {
        $cat = app(CategoryBuilder::class)->create($this->admin(), ['name_fa' => 'برنامه نویسی', 'name_en' => 'Programming', 'published' => true]);
        $r = $this->roadmap('Python course', 'دوره پایتون', ['category_id' => $cat, 'summary_en' => 'Learn Python from scratch']);
        $slug = (string) DB::table('roadmaps')->where('id', $r)->value('slug');
        $step = (int) DB::table('roadmap_steps')->value('id');
        $catSlug = (string) DB::table('roadmap_categories')->value('slug');

        $this->assertSame('Learning roadmaps for any subject · Pisheyar', $this->meta('/en/learn')['title']);
        $this->assertSame('Programming roadmaps · Pisheyar', $this->meta('/en/learn/c/'.$catSlug)['title']);
        $this->assertSame('Python course · Roadmap · Pisheyar', $this->meta('/en/learn/'.$slug, 'http://localhost/en/learn/'.$slug)['title']);
        $this->assertSame('Learn Python from scratch', $this->meta('/en/learn/'.$slug)['desc']);
        $lesson = $this->meta('/en/learn/'.$slug.'/lesson/'.$step);
        $this->assertStringEndsWith(' · Python course · Pisheyar', $lesson['title']);
        $this->assertStringContainsString('دوره پایتون', $this->meta('/learn/'.$slug)['title']);
        $this->assertSame('مسیرهای یادگیری برای هر موضوع · پیشه‌یار', $this->meta('/learn')['title']);

        $author = $this->member(['name' => 'Ada Lovelace', 'username' => 'ada_l']);
        $hub = $this->hubVideo('bbbbbbbbbbb', ['en', 'fa'], $author->id);
        $videoId = $hub['video']->id;
        $revId = $hub['revisions']['en']->id;
        $playlist = DB::table('playlists')->insertGetId(['user_id' => $author->id, 'title' => 'Calculus basics', 'description' => str_repeat('Limits and derivatives. ', 20), 'created_at' => now(), 'updated_at' => now()]);

        $this->assertSame('Community subtitles, summaries and playlists · Pisheyar', $this->meta('/en/community', 'http://localhost/en/community')['title']);
        $this->assertSame('زیرنویس، خلاصه و فهرست پخش جامعه · پیشه‌یار', $this->meta('/community')['title']);
        $this->assertSame('Leaderboard of top contributors · Pisheyar', $this->meta('/en/community/leaderboard')['title']);
        $this->assertStringEndsWith(' · Subtitles · Pisheyar', $this->meta('/en/community/video/'.$videoId)['title']);
        $this->assertStringEndsWith(' subtitles · Pisheyar', $this->meta('/en/community/revision/'.$revId)['title']);
        $pl = $this->meta('/en/community/playlist/'.$playlist);
        $this->assertSame('Calculus basics · Playlist · Pisheyar', $pl['title']);
        $this->assertStringEndsWith('…', $pl['desc']);   // a long description is cut cleanly, not mid-word
        $this->assertSame('ada_l · Profile · Pisheyar', $this->meta('/en/community/u/ada_l')['title']);
        $this->assertSame('ada_l · Followers · Pisheyar', $this->meta('/en/community/u/ada_l/followers')['title']);
        $this->assertSame('ada_l · Following · Pisheyar', $this->meta('/en/community/u/ada_l/following')['title']);
    }

    public function test_sign_in_pages_have_a_title_and_social_tags(): void
    {
        foreach (['/login' => 'ورود', '/register' => 'ساخت حساب'] as $url => $label) {
            $html = (string) $this->get($url)->assertOk()->getContent();
            $this->assertStringContainsString('<title>'.$label.' · Pisheyar</title>', $html);
            $this->assertStringContainsString('<meta property="og:title" content="'.$label.' · Pisheyar">', $html);
            $this->assertStringContainsString('name="twitter:description"', $html);
            $this->assertMatchesRegularExpression('#<meta name="description" content="[^"]{30,}">#u', $html);
            $this->assertStringContainsString('noindex', $html);   // account pages stay out of search results
        }
    }

    // ---- Android ---------------------------------------------------------------------------------------------

    private function release(array $apks = [], bool $mirrored = false): void
    {
        $id = DB::table('releases')->insertGetId(['tag' => 'v1.4.0', 'version' => '1.4.0', 'name' => 'v1.4.0', 'prerelease' => false, 'source' => 'github', 'published_at' => now(), 'synced_at' => now()]);
        DB::table('release_assets')->insert(['release_id' => $id, 'name' => 'Pisheyar_1.4.0_x64-setup.exe', 'size' => 1048576, 'sha256' => str_repeat('b', 64), 'url' => 'https://github.com/TheServat/pardeh/releases/download/v1.4.0/Pisheyar_1.4.0_x64-setup.exe', 'platform' => 'windows', 'arch' => 'x64', 'kind' => 'exe', 'visible' => true]);
        foreach ($apks as $name) {
            $m = AssetMatcher::match($name);
            DB::table('release_assets')->insert(['release_id' => $id, 'name' => $name, 'size' => 20971520, 'sha256' => str_repeat('c', 64), 'url' => 'https://github.com/TheServat/pardeh/releases/download/v1.4.0/'.$name,
                'platform' => $m['platform'], 'arch' => $m['arch'], 'kind' => $m['kind'], 'visible' => true, 'mirror_path' => $mirrored ? 'mirror/'.$id.'/'.$name : null]);
        }
    }

    public function test_android_abis_are_classified(): void
    {
        foreach (['Pisheyar_1.0.0_arm64-v8a.apk' => 'arm64', 'Pisheyar_1.0.0_armeabi-v7a.apk' => 'armv7', 'Pisheyar_1.0.0_x86_64.apk' => 'x64', 'Pisheyar_1.0.0_universal.apk' => 'universal', 'Pisheyar-1.0.0.apk' => 'universal'] as $name => $arch) {
            $this->assertSame(['platform' => 'android', 'arch' => $arch, 'kind' => 'apk'], AssetMatcher::match($name), $name);
        }
    }

    public function test_mobile_section_shows_real_screenshots_in_a_css_frame(): void
    {
        $page = $this->get('/en/')->assertOk()->assertSee('id="mobile"', false)->assertSee('Pisheyar on Android')->assertSee('Installing an APK')
            ->assertSee('/shots/phone-library.webp?v=', false)->assertSee('/shots/phone-community.webp?v=', false)->assertDontSee('mobile app is on the way', false);
        $html = (string) $page->getContent();
        $this->assertSame(2, substr_count($html, '<figure class="phone'), 'two phones, drawn with CSS');
        $this->assertStringNotContainsString(' style="', $html, 'the CSP allows no inline styles');
        $this->assertStringContainsString('script-src \'self\'', (string) $page->headers->get('Content-Security-Policy'));
        $this->assertStringNotContainsString('unsafe-inline', (string) $page->headers->get('Content-Security-Policy'));
        $this->get('/')->assertSee('پیشه‌یار روی اندروید');
        foreach (['phone-library', 'phone-community'] as $f) {
            $path = public_path('shots/'.$f.'.webp');
            $this->assertFileExists($path);
            $this->assertLessThan(120_000, filesize($path));
            $this->assertSame('RIFF', substr((string) file_get_contents($path, false, null, 0, 4), 0, 4));
        }
        // Home content: desktop, community, Learn and the three sign-in methods, in both languages.
        foreach (['MCP', 'local network', 'Community', 'Learn', 'Google, Telegram, Bale'] as $needle) {
            $this->assertStringContainsString($needle, $html);
        }
        $this->get('/')->assertSee('تلگرام')->assertSee('بله')->assertSee('جدول برترین‌ها');
    }

    public function test_apk_button_without_an_android_asset_is_a_calm_waiting_state(): void
    {
        $this->release();   // a release with a desktop file only
        $html = (string) $this->get('/en/')->assertOk()->assertSee('The first Android build is on its way.')->getContent();
        $this->assertStringNotContainsString('data-apk ', $html);
        $this->assertStringNotContainsString('Download APK for Android', $html);
        $this->assertStringNotContainsString('play-badge', $html);   // no Play URL yet
        $this->get('/en/download')->assertOk()->assertSee('The first Android build is on its way.');
        $this->get('/')->assertSee('نخستین نسخهٔ اندروید در راه است.');
        DB::table('releases')->delete();   // and with no release at all
        $this->get('/en/')->assertOk()->assertSee('The first Android build is on its way.');
    }

    public function test_apk_button_prefers_arm64_and_lists_the_other_abis(): void
    {
        $this->release(['Pisheyar_1.4.0_armeabi-v7a.apk', 'Pisheyar_1.4.0_arm64-v8a.apk', 'Pisheyar_1.4.0_x86_64.apk']);
        $html = (string) $this->get('/en/')->assertOk()->assertSee('Download APK for Android')->getContent();
        preg_match('#<a class="btn magnetic" href="([^"]+)" data-apk data-direct="([^"]+)"#', $html, $m);
        $this->assertSame('https://github.com/TheServat/pardeh/releases/download/v1.4.0/Pisheyar_1.4.0_arm64-v8a.apk', $m[1]);
        $this->assertSame($m[1], $m[2]);
        $this->assertStringContainsString('Pisheyar_1.4.0_arm64-v8a.apk', $html);
        $this->assertStringContainsString('20 MB', $html);
        $this->assertStringContainsString('ARM 32-bit (older phones)', $html);
        $this->assertStringContainsString('x86_64 (emulators and some tablets)', $html);
        $this->assertStringNotContainsString('The first Android build is on its way.', $html);
        $this->get('/en/download')->assertSee('Download APK for Android')->assertSee('Pisheyar_1.4.0_armeabi-v7a.apk');
    }

    public function test_apk_button_falls_back_to_universal_and_hides_other_builds_when_alone(): void
    {
        $this->release(['Pisheyar_1.4.0_universal.apk']);
        $html = (string) $this->get('/en/')->assertOk()->assertSee('Pisheyar_1.4.0_universal.apk')->getContent();
        $this->assertStringNotContainsString('Other builds:', $html);
        $card = DownloadCards::android(['assets' => [['id' => 1, 'platform' => 'android', 'arch' => 'x64', 'kind' => 'apk', 'name' => 'x', 'size' => 1, 'url' => 'u', 'mirrored' => false]]]);
        $this->assertNull($card['primary'], 'an emulator-only build is never the default download');
        $this->assertSame([], $card['others']);
    }

    public function test_apk_button_uses_the_hub_mirror_when_the_file_is_mirrored(): void
    {
        $this->release(['Pisheyar_1.4.0_arm64-v8a.apk'], mirrored: true);
        $id = DB::table('release_assets')->where('kind', 'apk')->value('id');
        $html = (string) $this->get('/en/')->assertOk()->getContent();
        $this->assertStringContainsString('href="http://localhost/dl/'.$id.'/Pisheyar_1.4.0_arm64-v8a.apk" data-apk', $html);
        $this->assertMatchesRegularExpression('#data-direct="[^"]+"\s+download#', $html);   // same-origin file: the browser saves it
    }

    public function test_android_platform_can_be_switched_off_and_play_url_is_optional(): void
    {
        $this->release(['Pisheyar_1.4.0_arm64-v8a.apk']);
        Settings::set('releases.platforms', ['windows' => true, 'macos' => true, 'linux' => true, 'android' => false]);
        $this->get('/en/')->assertOk()->assertSee('The first Android build is on its way.')->assertDontSee('data-apk ', false);
        Settings::set('releases.platforms', ['windows' => true, 'macos' => true, 'linux' => true, 'android' => true]);

        $this->assertStringNotContainsString('play-badge', (string) $this->get('/en/')->getContent());
        Settings::set('site.play_url', 'https://play.google.com/store/apps/details?id=ir.oly.app');
        $this->get('/en/')->assertOk()->assertSee('class="play-badge" href="https://play.google.com/store/apps/details?id=ir.oly.app"', false)->assertSee('Get it on Google Play');
    }

    public function test_play_url_setting_only_accepts_https_play_links(): void
    {
        $base = ['site_name' => 'Pisheyar', 'org_name' => 'Pisheyar', 'repo_url' => 'https://github.com/x/y', 'captcha_level' => 'normal'];
        $this->actingAs($this->admin())->withSession(['admin_2fa' => true, 'admin_confirmed_at' => time()]);
        $this->post('/admin/settings', $base + ['play_url' => 'https://evil.example/app'])->assertSessionHasErrors('play_url');
        $this->post('/admin/settings', $base + ['play_url' => 'http://play.google.com/store/apps/details?id=x'])->assertSessionHasErrors('play_url');
        $this->assertSame('', Settings::get('site.play_url'));
        $this->post('/admin/settings', $base + ['play_url' => 'https://play.google.com/store/apps/details?id=ir.oly.app'])->assertSessionHasNoErrors();
        $this->assertSame('https://play.google.com/store/apps/details?id=ir.oly.app', Settings::get('site.play_url'));
        $this->post('/admin/settings', $base)->assertSessionHasNoErrors();   // cleared again: the badge disappears
        $this->assertSame('', Settings::get('site.play_url'));
    }

    public function test_cms_copy_published_before_the_new_sections_still_renders(): void
    {
        $old = Cms::defaults('en');
        foreach (['mobileTitle', 'apkCta', 'hub', 'hubTitle', 'mobilePoints', 'mobileShots'] as $k) {
            unset($old[$k]);
        }
        DB::table('cms_entries')->insert(['key' => 'landing.en', 'published' => json_encode($old), 'published_at' => now(), 'updated_at' => now()]);
        Settings::bump();
        $this->get('/en/')->assertOk()->assertSee('Pisheyar on Android')->assertSee('Learn together');
        $this->assertSame(Seo::title('x'), 'x · Pisheyar');
    }
}
