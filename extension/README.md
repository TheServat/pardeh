# Pisheyar cookies extension

Sends your YouTube cookies to the Pisheyar app on the same computer, so downloads pass YouTube's "confirm you're not a bot"
check. Use a **secondary Google account**: these cookies grant access to that account.

Only `youtube.com` / `google.com` cookies are read (https), and they are sent only to `http://127.0.0.1` (the Pisheyar app).
Privacy policy text: [store/privacy.md](store/privacy.md).

## For users

The Pisheyar desktop app ships this folder (`<install folder>/extension`, for example `%LOCALAPPDATA%\Pisheyar\extension`).
In Pisheyar: **Settings > Browser cookies > Connect your browser**.

1. Pick your browser (Chrome, Edge, Brave and Firefox are detected).
2. Chrome / Edge / Brave: press "Show the extension folder", open the extensions page ("Open Chrome" or copy the
   address), turn on Developer mode, "Load unpacked", choose that folder.
   Firefox: with a signed build the button "Add the extension to Firefox" installs it in one click; without one, use
   `about:debugging` > "Load Temporary Add-on" > `manifest.json`.
3. Press **Connect automatically**. A page opens in your browser, the extension pairs with Pisheyar and sends the cookies.
   The section shows "Extension connected" and when cookies were last received.

Pasting the pairing token into the extension popup still works as a fallback.

## Automatic pairing (design)

* Pisheyar creates a one-time code (128+ bits, valid 2 minutes, single use, at most 5 outstanding, only a hash kept) and opens
  `http://127.0.0.1:<port>/oly-pair#<code>` in the chosen browser. The code is in the URL **fragment**: it is never sent
  to a server, so it cannot appear in any log (the engine log also redacts query strings).
* The page script removes the code from the address bar and offers it to the extension with `window.postMessage`.
* The extension's content script runs **only** on `http://127.0.0.1/oly-pair`, accepts the message only from that
  window and origin, and passes it to the background worker. The worker takes the port from the sender's own URL,
  checks the sender is its own content script, and trades the code for the pairing token at
  `POST /api/cookies/redeem`. The engine accepts that only with a `chrome-extension://` / `moz-extension://` origin, a valid
  unused code, and under the same failure throttle as the token check (10 failures per minute, then 429).
* Then the worker stores token, port and preferred port and sends the cookies once. Rotating the token in Settings voids the pairing.
* No website can pair: web pages cannot set the extension origin, and the code is never visible to them.
  Residual risk: other software on the same computer that already runs a local web server is inside the trust
  boundary of the PC (it could read the browser's cookies directly anyway).
* The desktop app tries the same stable loopback port on every start (see `docs/packaging.md`). The worker stores the port
  and the `preferred_port` reported by `GET /api/health`; the popup probes the stored port, then the preferred one, so it
  reconnects after a restart without pairing again, also when a fallback port was used at pairing time. Only if neither
  answers press "Connect automatically" again.

Tests: `node --test extension/pairing.test.mjs` (extension), `backend/tests/test_extension_pairing.py` (engine).

## Publishing (later) and the one-click install

Until a store listing exists, the guided developer-mode flow above is used. The app opens the **store page in the
chosen browser** (true one click) as soon as a URL is set in
`backend/pardeh/services/browserext.py`:

```python
STORE_URLS = {"chrome": "", "edge": "", "firefox": ""}   # brave uses the "chrome" entry
```

Fill the entry after publishing; no UI change is needed.

* **Chrome Web Store** (https://chrome.google.com/webstore/devconsole, one-time developer fee): upload a zip of this folder
  with `manifest.json` at the root (leave out `README.md`, `store/`, `*.test.mjs`, `package.json`). Describe the single
  purpose ("send YouTube cookies to the local Pisheyar app") and justify the `cookies` permission and the hosts
  (`youtube.com`/`google.com` cookies; `127.0.0.1` for the local app). Use the privacy text in `store/privacy.md`.
* **Edge Add-ons** (Partner Center, https://partner.microsoft.com/dashboard/microsoftedge): same zip and texts.
* **Firefox (AMO)**: the gecko id is `cookies@oly.ir` (permanent once signed). Self-distributed (unlisted) signing:
  `python scripts/sign_firefox_ext.py` with `AMO_JWT_ISSUER` / `AMO_JWT_SECRET` (from addons.mozilla.org > Developer Hub >
  API keys) in the environment or in `%USERPROFILE%\.oly-secrets\amo.env`. It writes `extension/oly-cookies.xpi`
  (git-ignored); the installer bundles it and the button then opens it in Firefox. Without keys the script skips and the
  app shows the `about:debugging` steps. The release workflow runs it on Windows when the repository secrets of the same names
  exist. AMO accepts each version number once: bump `manifest.json` `version` before each signing.
* Chrome and Edge cannot install an off-store extension from a program (no registry or command-line install), so a store
  listing is the only way to one click there.
