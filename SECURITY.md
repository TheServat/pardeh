# Security

Pardeh is a local application. By default it listens on `127.0.0.1` only. LAN access is opt-in and protected by an
access token.

Please report vulnerabilities privately to theservat.mail@gmail.com, not in a public issue. Include steps to reproduce.

Never attach your `data/` folder, `cookies.txt`, `secrets.json` or API keys to an issue.

## What the local API enforces

* **Host and Origin.** Only `127.0.0.1`, `localhost` and `[::1]` on the app's own port are accepted as Host (DNS rebinding). A request
  that carries an `Origin` must come from the Tauri webview or the SPA on the app's exact origin; other origins, other localhost ports and
  `null` get 403. With LAN access on, a phone's own address is accepted the same exact way. For development, extra exact origins can be
  listed in `OLY_DEV_ORIGINS` (the Vite dev server in `scripts/dev.py`).
* **CSRF.** POST, PUT, PATCH and DELETE need the `X-Oly-Client` header (the web app sends it) or the desktop launch token header.
* **LAN devices** may browse and play but cannot change settings or secrets, import files, run the updater, install models or read the
  cookie pairing token: those routes answer 403 `local_only`.
* **Imports** accept only YouTube URLs (strict URL parser) and ids that match `^[A-Za-z0-9_-]{1,64}$`; yt-dlp runs with the generic
  extractor disabled and every ffmpeg/ffprobe call on local files uses `-protocol_whitelist file,pipe`.
* **Logs** redact query strings, so the launch token (`/__launch?t=...`) never reaches `backend.log`. The token is exchanged once for an
  HttpOnly, SameSite=Strict cookie; the URL form remains because the webview has to navigate to it.
* **Files.** `secrets.json`, `cookies.txt`, the pairing and LAN tokens are written with mode 0600 from creation (and a restricted ACL on Windows).
* **Browser hardening.** The SPA is served with a CSP (no inline scripts, no framing, same-origin only), `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer` and `frame-ancestors 'none'`.
