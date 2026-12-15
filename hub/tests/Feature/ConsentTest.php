<?php

namespace Tests\Feature;

use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

/** Analytics consent: the banner and the deferred loader exist on public site pages only, and the CSP stays strict. */
class ConsentTest extends TestCase
{
    use RefreshDatabase;

    public function test_public_pages_carry_the_banner_the_loader_and_the_settings_link_in_both_languages(): void
    {
        $fa = $this->get('/')->assertOk();
        $fa->assertSee('id="consent"', false)->assertSee('data-ga="G-RXXJDHL8EL"', false)->assertSee('/assets/consent.js', false)
            ->assertSee('data-consent="accept"', false)->assertSee('data-consent-open', false)->assertSee('تنظیمات کوکی');
        $this->assertStringNotContainsString('googletagmanager.com/gtag', $fa->getContent(), 'gtag must load only after Accept');

        $this->get('/en/')->assertOk()->assertSee('Cookie settings')->assertSee('No, thanks');
    }

    public function test_banner_is_absent_outside_the_public_site(): void
    {
        $this->get('/login')->assertOk()->assertDontSee('id="consent"', false)->assertDontSee('data-ga=', false);
        $this->get('/admin')->assertRedirect('/login');
    }

    public function test_csp_allows_only_the_google_analytics_hosts_and_stays_strict(): void
    {
        $csp = (string) $this->get('/')->headers->get('Content-Security-Policy');
        $this->assertStringContainsString("script-src 'self' https://*.googletagmanager.com;", $csp);
        $this->assertStringContainsString('https://*.analytics.google.com', $csp);
        $this->assertStringContainsString("default-src 'self'", $csp);
        $this->assertStringContainsString("frame-ancestors 'none'", $csp);
        $this->assertStringNotContainsString('unsafe-inline', $csp);
        $this->assertStringNotContainsString('unsafe-eval', $csp);
    }
}
