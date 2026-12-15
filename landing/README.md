# Pisheyar landing (pisheyar.com)

A static, bilingual landing page (Persian at `/`, English at `/en/`) that runs until the Hub's own site replaces it.
Fonts, images and scripts are served from the site, under a strict Content-Security-Policy. The one external request is Google Analytics, loaded only after the visitor accepts the consent banner (`src/consent.js`); "Cookie settings" in the footer changes the choice later.

* `src/strings.json` holds every text (fa and en); `src/site.css` and `src/site.js` the look and the small enhancements
  (hero player demo that types subtitles word by word and taps a word, off-screen/hidden-tab pausing, light parallax and tilt, mobile menu, screenshot tabs, translation-route switch, OS-aware download cards that read the latest GitHub release).
  Design: calm light paper page alternating with deep-indigo night sections; amber for calls to action and for the tapped word. The motion
  is the product itself (animated HTML/CSS/SVG mockups), transform/opacity only, paused off screen, with a static final state for
  reduced motion and no-JS. Inline styles are never used (strict CSP): positions are set through the CSSOM.
* `src/bg.js` is the page background: drifting English and Persian words on one fixed canvas (night sections get their own ink); it turns an amber word into its pair now and then, pauses off screen, and is a static frame with reduced motion (CSS fallback words without JS).
* `python landing/build.py` builds `landing/dist` (hashed assets, robots.txt, sitemap.xml with hreflang, llms.txt, 404).
* Screenshots come from `brand/screenshots/`, the icon and cover from `brand/`.

## Deploy a change

```bash
bash landing/deploy/deploy.sh          # asks for the server password once (or uses your own ssh key)
```

It builds, uploads a new release to `/opt/oly/landing/www/releases/<time>`, switches the `current` link atomically,
checks the site and switches back if the check fails. The last five releases are kept.

## How it runs on the server (one-time setup, already done)

* `/opt/oly/landing/compose.yml`: container `oly-web` (caddy:2-alpine, read-only, 64 MB, no host ports) on the
  `edge` network.
* `/opt/edge/Caddyfile` ends with the `pisheyar.com` block from `deploy/oly.caddy`; the shared `edge-caddy` (own compose project in `/opt/edge`) owns ports 80/443,
  gets the certificate and proxies to `oly-web`. A backup of the file before the change is next to it
  (`Caddyfile.bak-oly-*`). Change it only with `caddy validate` followed by `caddy reload` (never a restart).
