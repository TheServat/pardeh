# Pisheyar Hub

> Licence: the Hub is proprietary (all rights reserved, see `hub/LICENSE`) and is not covered by the GPL-3.0-or-later
> that applies to the desktop app. The two communicate only over HTTP; no Hub code is linked into the desktop.

The Hub is the community server for the Pisheyar desktop app, running at **pisheyar.com**: shared subtitles and summaries, forks and
votes, playlists, a leaderboard, private sync between a person's own devices, and the website (landing, downloads, admin).
It lives in `hub/` (Laravel 12, PHP 8.3). Production runs PostgreSQL 16; MySQL 8 / MariaDB 10.6 and SQLite work too.

فارسی: خلاصهٔ راه‌اندازی در بخش «راه‌اندازی روی سرور موجود (فارسی)» در انتهای این سند است.

- [Deploy on the existing server](#deploy-on-the-existing-server) (first)
- [Other targets: dedicated VPS, shared hosting](#other-targets)
- [Cloudflare](#cloudflare) · [Mail, Google, Kelid](#mail-google-and-kelid) · [Telegram and Bale sign-in](#telegram-and-bale-sign-in) · [Usernames and avatars](#usernames-and-avatars)
- [Desktop client](#desktop-client) · [Storage format](#storage-format) · [Search and ranking](#search-and-ranking) · [Sync protocol](#sync-protocol) · [Private library](#private-library) · [Mobile client](#mobile-client) · [Privacy](#privacy)
- [Outbound connections](#outbound-connections) · [Admin](#admin) · [CI](#ci-steps) · [Third-party notices](#third-party-notices)
- [راه‌اندازی روی سرور موجود (فارسی)](#راهاندازی-روی-سرور-موجود-فارسی)

## Deploy on the existing server

Target: the shared Ubuntu 24.04 server (2 vCPU, 1.9 GB RAM + 2 GB swap) where Caddy already owns ports 80/443 on the Docker
network `edge` (the shared front Caddy `edge-caddy` is its own compose project in `/opt/edge`; names are variables in `deploy/_common.sh`). The Hub adds no host ports and never touches the other stacks.

```
/opt/oly/
  docker-compose.yml   project "oly": web (nginx, 32 MB), app (php-fpm, 256 MB), worker (queue + scheduler, 160 MB), db (PostgreSQL 16, 192 MB)
  .env                 secrets, created once on the server (random APP_KEY and DB_PASSWORD), mode 600
  backups/             pg_dump + storage archive, newest 14 kept
```

Memory: hard limits add up to 640 MB, typical use is about 330 MB. php-fpm runs `ondemand` with at most 4 children and
`memory_limit` 128 MB; PostgreSQL uses `shared_buffers=64MB`, `work_mem=4MB`, `max_connections=20`. Images are built on
**your computer** and shipped with `docker save | ssh docker load`, so the small server never compiles anything.

### Steps (all run from your computer, in Git Bash, WSL, Linux or macOS)

1. `bash hub/deploy/detect.sh` reads the server and changes nothing: memory, who owns 80/443, the Caddy network subnet.
2. `bash hub/deploy/install-coexist.sh` creates `/opt/oly`, a random `.env` (APP_KEY, DB_PASSWORD, the Caddy subnet as
   `HUB_TRUSTED_PROXIES`) and copies the helper scripts. It never edits ufw, sshd, the proxy, other containers or system packages.
3. Edit `/opt/oly/.env`: mail (`MAIL_*`) and, optionally, `GOOGLE_CLIENT_ID/SECRET`. On a server created before the security
   hardening also add `SESSION_SECURE_COOKIE=true`, `SESSION_ENCRYPT=true` (existing sessions end once) and
   `HUB_API_FALLBACK_HOSTS=pisheyar.yaadestan.ir`; `APP_DEBUG` must be `false`. New servers get these from `.env.production.example`.
4. `bash hub/deploy/deploy.sh` builds both images, uploads them, takes a database dump, runs migrations in a one-off
   container, starts the stack, waits for health and **rolls back automatically** if the check fails. The newest 3 images are
   kept. Run it again for every release.
5. `bash hub/deploy/switch-from-landing.sh` changes `reverse_proxy oly-web:80` to `oly-hub:80` in the pisheyar.com block of
   `/opt/edge/Caddyfile` (backup first, in-place write because the file is bind-mounted), runs `caddy validate`, a graceful
   `caddy reload`, checks the site, and removes the temporary `oly-landing` project. Any failure restores the backup. This is the
   only step that edits a file outside `/opt/oly`; run it yourself when you are ready.
6. Cron on the server: `0 4 * * * /opt/oly/backup.sh >> /opt/oly/backups/backup.log 2>&1`. Restore: `/opt/oly/restore.sh <timestamp>`.
7. Create the first admin: `docker exec -it oly-app php artisan tinker --execute="App\Models\User::where('email','you@example.com')->update(['role'=>'admin']);"`
   (register normally first). The next visit to `/admin` walks you through two-step verification (TOTP).

The Caddy block is in `hub/deploy/oly.caddy` (for a fresh Caddyfile). The container alias is **`oly-hub`**; `oly-web` belongs to the
temporary static landing.

### Real client addresses

Laravel trusts forwarded headers only from known peers (`App\Http\Middleware\ResolveClientIp`): `CF-Connecting-IP` only when the
connecting peer is inside Cloudflare's published ranges, and `X-Forwarded-For` only from `HUB_TRUSTED_PROXIES` (Caddy's Docker
subnet). Anything else is ignored, so a visitor cannot forge their address and rate limits keep working.
`HUB_BEHIND_CLOUDFLARE=true` keeps a weekly-refreshed copy of Cloudflare's ranges, falling back to the last good copy.

The real chain is Cloudflare, then Caddy, then the Hub, and Caddy (without `trusted_proxies`) replaces `X-Forwarded-For` with its own
peer, the Cloudflare edge. So when the peer is a trusted proxy and the forwarded hop is a Cloudflare address, the Hub takes the
visitor from `CF-Connecting-IP` (validated as an IP). If the hop is not a Cloudflare address (someone reached Caddy directly), the
header is ignored. The Cloudflare list lives in one place (`config/hub.php`, refreshed weekly by `hub:refresh-cloudflare-ips`).
The Caddy-side alternative is documented at the bottom of `hub/deploy/oly.caddy`: `trusted_proxies` is a **global** option (the
global options block at the top of the shared Caddyfile, not a site block) and changes how every site on that Caddy treats
`X-Forwarded-*`, so the app-side handling above is the supported way and no Caddy change is needed.

### Direct fallback host (pisheyar.yaadestan.ir)

A second name, `pisheyar.yaadestan.ir` (A record to the server, **no Cloudflare**), lets the apps reach the Hub when Cloudflare is
blocked; the apps try `https://pisheyar.com` first, then this host. It serves **the API only**:

- `HUB_API_FALLBACK_HOSTS=pisheyar.yaadestan.ir` (exact host names, comma separated). On such a host the Hub answers `/api/*` and `/up`;
  every other path (landing, downloads, login, admin, OAuth callbacks, e-mail links, `robots.txt`) is **404, never a redirect**
  (`FallbackHostGuard`, before anything else). Links generated while serving it (for example the device-login `verification_uri`)
  point at `APP_URL`. Plain http on this host redirects to https on the same name only; any other unknown Host still goes to `APP_URL`.
- Caddy: `hub/deploy/oly-fallback.caddy` proxies `/api/*` and `/up` to `oly-hub:80` and answers 404 for the rest (before the Hub switch
  only `/up` answers "ok"). `switch-from-landing.sh` replaces the block in `/opt/edge/Caddyfile` with this file in the same step as
  the pisheyar.com switch (one backup, `caddy validate`, graceful reload, checks that `/up` answers and `/` is 404, automatic rollback).
- Client address: the peer is Caddy and Cloudflare is not involved, so only Caddy's `X-Forwarded-For` counts and `CF-Connecting-IP`
  is ignored on this host (a client could send a fake one directly). Do not add `trusted_proxies` for this site.
- On an existing server add `HUB_API_FALLBACK_HOSTS=pisheyar.yaadestan.ir` to `/opt/oly/.env` and restart (`docker compose up -d`).

### Security notes

- **Captcha (Kelid)**: only a request authenticated by a real Sanctum token on an `/api/*` route skips it. A bare
  `Authorization: Bearer ...` header never does, and web (session) routes are never exempt.
- **Google sign-in** requires Google's `email_verified` claim. An existing local account with that address is linked only when
  its email was already verified locally. If it was never verified (the pre-hijack case: someone registered the address with a
  password first), Google's proof makes the Google user the owner and, in one transaction, the Hub sets a random unusable password,
  deletes every app token and other session, marks the address verified, links Google and writes `user.google_takeover` to the
  audit log. An account already linked to a different Google account is refused.
- **Sign-in throttle**: per address+IP (5), per IP (30) and per account across all addresses (15 failures in 15 minutes). Trade-off:
  someone can slow sign-in for a known address down for a few minutes; the owner can still reset the password.
- **Staff**: moderators need two-step verification (TOTP) like admins; sensitive admin writes also need a recent password.
- **Password reset** signs out every app and every other browser session (database session driver) and rotates the remember token.
- **Release files**: only `https://github.com/<HUB_GITHUB_REPO>/releases/download/...` is fetched or linked; redirects are followed
  by hand and only to `objects.githubusercontent.com` / `release-assets.githubusercontent.com`. Downloads are streamed with a hard
  byte limit (the declared size, at most 600 MB), must match the declared size and the `SHA256SUMS` hash, and `SHA256SUMS` itself is
  capped at 256 KB. Links are re-checked when rendered; a stored foreign URL falls back to the repository's releases page.
- **Idempotency keys**: a claim whose first request died (status never stored) is abandoned after 5 minutes and taken over by the
  next retry (compare-and-delete), instead of answering 409 for two days. Finished keys are kept 2 days.
- **Device tokens** expire after 90 days **without use** (`SANCTUM_EXPIRATION`); a token that is used slides forward at most once a
  day, server-side (`SlideApiToken`), so the apps need no change and no refresh endpoint. No absolute cap: a token in daily use lives
  until revoked (Account, devices; password reset; ban). A stolen token that is not used stops working after the window.
- **HTTPS redirect** goes only to the `APP_URL` host (never the request's Host header) or to a configured fallback host.
- **Production guard**: the app refuses to boot with `APP_ENV=production` and `APP_DEBUG=true`.

### Operations

| Task | Command (on the server, in `/opt/oly`) |
| --- | --- |
| Logs | `docker compose logs -f app worker` |
| Artisan | `docker compose exec app php artisan <command>` |
| Status | `docker compose ps` |
| Roll back by hand | `OLY_TAG=<older tag> docker compose up -d` (tags: `docker images oly-hub`) |
| Sync releases now | admin, Downloads, "Sync from GitHub now" |

Migrations are forward-only: keep each release compatible with the previous code for one step so a rollback of the code is safe;
the pre-migration dump is the way back for data.

## Other targets

**Dedicated VPS**: `bash hub/deploy/provision-fresh.sh --i-understand-this-is-a-dedicated-vps` installs Docker and a Caddy with
automatic HTTPS (it refuses without the flag and asks for the host name). Then run `install-coexist.sh` and `deploy.sh` as above.
Do not use it on a server that hosts anything else.

**Shared hosting** (PHP 8.3, MySQL 8 or MariaDB 10.6): upload `hub/` (run `composer install --no-dev` locally first), point the
document root at `hub/public`, copy `.env.example` to `.env`, set `DB_*`, `APP_URL`, `php artisan key:generate`,
`php artisan migrate --force`. There is no worker: set `QUEUE_CONNECTION=database` and add one cron line,
`* * * * * php /path/hub/artisan schedule:run`, which also drains the queue. Search then uses the MySQL ngram or the portable gram
table strategy automatically. With Cloudflare in front, add the `.htaccess` snippet below so only Cloudflare reaches the origin.

```apache
# hub/public/.htaccess (add at the top; refresh the list from https://www.cloudflare.com/ips-v4 and ips-v6)
<RequireAny>
  Require ip 173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18
  Require ip 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13
  Require ip 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22
</RequireAny>
```

## Cloudflare

- DNS: `pisheyar.com` proxied (orange cloud). SSL/TLS mode **Full (strict)** with an Origin CA certificate on the origin, or the mode
  you already use for the other sites on this server. Always Use HTTPS on; HSTS stays in the app and Caddy.
- Cache Rules: **bypass cache** for `/api/*`, `/admin*`, `/login`, `/register`, `/auth/*`, `/device*`, `/account*`, `/sync*`,
  `/kelid/*`, `/forgot-password`, `/reset-password/*`, `/email/*`. Everything else is anonymous and may be cached; the app already
  sends `private, no-store` for anything with a cookie or token, `public, s-maxage=300` + ETag for anonymous pages, and one-year
  immutable caching for `/assets`.
- When you publish landing changes the app bumps a content version, so pages are right at the origin immediately. If Cloudflare
  caches HTML, purge `/` and `/en/` (the 5-minute `s-maxage` also expires on its own).
- Upload limit: the plan's 100 MB request limit is far above the Hub's 12 MB; payloads are small by design.
- WAF: keep managed rules on; add a rate-limit rule for `/login` and `/register` as a second layer (the app also throttles).
  Do not challenge `/api/*` or `/sync*` (the desktop app cannot solve browser challenges).
- Real IP: no Cloudflare setting needed; see "Real client addresses".

## Mail, Google, and Kelid

**Mail**: set `MAIL_HOST/PORT/USERNAME/PASSWORD/FROM_ADDRESS` in `.env` (any SMTP). Sign-up verification and password reset
depend on it. Without it mails go to the log only.

**Google sign-in**: create an OAuth client (type Web), authorised redirect URI `https://pisheyar.com/auth/google/callback`, put the id and
secret in `.env`. When they are empty the button is hidden. Google accounts are linked to an existing user only by an email Google has verified, and never by an unverified one (see "Security notes").

**Kelid (puzzle captcha)** replaces Cloudflare Turnstile completely; there is no Turnstile code, script or CSP entry. The Hub
talks to it through the `CaptchaVerifier` port (`app/Domain/Captcha`). The adapter `KelidCaptcha` uses the PHP package
`tejaratshayan/kelid` when it is installed and **fails closed** otherwise: protected forms refuse to submit and
`/kelid/challenge` answers 503. The web element is the self-hosted `public/assets/kelid.min.js` (CSP allows `worker-src 'self' blob:`).
Per action the admin turns it on and chooses the difficulty (Admin, Settings): sign-up, sign-in after repeated failures, password
reset, verification resend, device codes, anonymous reports, contact, costly actions. The desktop and mobile apps use tokens and
never see a captcha; rate limits still apply to them. Until the PHP package is published and added to `composer.json`, leave the
toggles off (the default); tests use `FakeCaptcha`.

## Telegram and Bale sign-in

Both can sign in **and** sign up, on the web sign-in page and therefore also in the device flow (`/device`) that the desktop and
Android apps open in a browser or Custom Tab. A signed-in user links or unlinks them on the account page. A messenger whose env
values are empty is hidden everywhere.

**How they differ.** Telegram has an official OpenID Connect login, so Telegram uses it (full-page redirect, no widget, no popup,
no bot webhook). Bale has no login product and no OAuth, so Bale uses a bot: deep link, shared contact, Confirm button.

### Telegram (OpenID Connect)

Authorization Code with PKCE (S256), `state` and `nonce` kept in the server-side session. Scope `openid profile phone`.
Authorize `https://oauth.telegram.org/auth`, token `https://oauth.telegram.org/token` (Basic auth with client id and secret), keys
`https://oauth.telegram.org/.well-known/jwks.json` (cached 1 hour, refreshed once on an unknown `kid`). The `id_token` is verified:
RS256 signature only, `iss`, `aud` = client id, `exp`, `nonce`. There is no userinfo endpoint, so the claims come from that token.
The identity key is the token's `sub`; the phone is `phone_number` (digits without plus, normalised like every phone).
If the person declines the phone scope: a Telegram identity that is already linked still signs in; otherwise **no account is
created** and the page explains that the phone number is needed to avoid a second account.

### Bale (bot flow)

1. The browser asks for a one-time request (`POST /auth/bale/start`). The page shows a button (`https://ble.ir/<bot>?start=<nonce>`)
   and, on desktop only, a QR code with the same link. Phones open the Bale app directly and show no QR.
2. The bot gets `/start <nonce>`. A new person is asked to share the contact (request_contact button); a known person skips this.
3. The bot shows "Sign in to Pisheyar on Chrome / Windows / IP 203.0.x.x, account S*** (a***@e***)?" with Confirm and Cancel.
4. The page polls (`/auth/bale/status`, also at once when the tab becomes visible again) and, once confirmed, posts
   `/auth/bale/complete` to finish the session. In the device flow the user then lands back on the `/device` approval step.

Security: the nonce is 192 random bits, stored only as a SHA-256 hash, valid 5 minutes, single use, and the request is bound to the
browser session that created it (a hash of a random session value). Someone else's browser, or a session value forged elsewhere,
can neither read the status nor complete it, so a link sent to a victim cannot sign the attacker's browser in. The first Bale user
to open the link owns the request (conditional UPDATE). The Confirm tap is accepted only from that same Bale user, row-locked so a
double tap decides once. The contact counts only when `contact.user_id` equals the sender's id (a forwarded contact is refused).
Limits: 12 starts or completions per minute per IP, 90 polls per minute per IP, 20 bot updates per minute per Bale user.

Updates (webhook): `POST /api/v1/webhooks/bale/<secret>`. Bale's `setWebhook` accepts only a `url` (no secret-token header, HTTPS on
port 443 or 88), so the credential is a long secret in the path, compared in constant time; a wrong secret is a plain 404. The secret
is `BALE_WEBHOOK_SECRET` if you set one (32 to 128 of `A-Za-z0-9_-`), otherwise it is derived from `APP_KEY` and the bot token, so no
extra env value is needed (rotating either changes it: run `messenger:webhook set` again). The request is acknowledged at once and
queued; each update is applied once (`messenger_updates` primary key, written in the same transaction as the state change); sends to Bale
run after the commit with a 4 s connect and 8 s total timeout and two retries with backoff; tokens never appear in logs or errors.

### Accounts, phone numbers and duplicates

- Data model: `users.email` is now nullable (messenger-only accounts; the unique index stays, many NULLs are allowed), plus
  `users.phone` (E.164, unique) and `phone_verified_at`; `user_identities` (provider, provider user id, unique; one per messenger per
  user); `messenger_logins` (bot requests, purged hourly, the phone is cleared as soon as a request is decided);
  `messenger_updates` (deduplication, purged after 3 days).
- One function (`App\Domain\Messenger\Phone`) normalises every number before any lookup or write, and the `User` model applies it on
  assignment: Persian and Arabic-Indic digits, spaces, dashes, brackets and invisible characters (LRM, RLM, ZWNJ, NBSP, BOM) are removed;
  `09121234567`, `9121234567` (decision: ten digits starting with 9 is an Iranian mobile whose zero was dropped), `989121234567`,
  `+989121234567`, `00989121234567` all become `+989121234567`; any other number without plus and without a leading 0 is international
  digits (Telegram's `971577777777` becomes `+971577777777`); the result must be E.164, and an Iranian number must be +98 and ten digits.
  No phone library was added; the rules are covered by `tests/Unit/PhoneTest.php`.
- Sign-in decision: a known (provider, id) identity signs in to its account; otherwise a verified phone that is already on an account
  signs in to **that** account and the identity is attached (audit `user.identity_linked`); otherwise a new account is created
  (needs sign-up to be open; audit `user.created_via_messenger`). A banned account never signs in. If the matching account is
  already linked to a different account of the same messenger, sign-in is refused instead of taking it over.
- The person sees which account they are entering: in the bot (masked name and email or phone) and, for Telegram, on a page before
  the identity is attached to an existing account.
- Accounts without an email: password reset and email verification do not apply, the verified phone stands in for `verified`
  (so `/device` works), the API returns `email: null`, the admin lists show the masked phone, staff roles are refused (staff need a
  password for sensitive actions), and account deletion asks for the word `DELETE` instead of a password.
- Unlinking is refused when it is the last way to sign in (identities + Google + a usable password; audit `user.identity_unlinked`).
- **Residual risk:** carriers recycle phone numbers, and a messenger-verified phone match is treated as the same person. Whoever
  gets a recycled number and a messenger account on it can sign in to the previous owner's Pisheyar account that holds that number.
  Mitigations: the account is shown before completing, every link is audited, and linking the same messenger twice is refused. Owners
  who want more can require a password-protected account to confirm by email first.

### Owner steps

1. **Telegram.** In @BotFather create (or pick) the bot, then open the bot, **Login Widget** (Bot Settings): add the origin
   `https://pisheyar.com` and the redirect URL exactly `https://pisheyar.com/auth/telegram/callback` under **Allowed URLs**, and keep the default
   RS256. Copy the **Client ID** (the bot id) and **Client Secret** from the same screen (this is not the bot token). Set the bot's
   name, description and picture with `/setname`, `/setdescription`, `/setuserpic`.
2. **Bale.** In the Bale bot maker (the `botfather` bot in Bale) create a bot, copy its token and username. Set the name and description, and
   the command `/start` if the maker asks for commands. The token must be the full `<id>:<secret>` value.
3. In `/opt/oly/.env`: `TELEGRAM_CLIENT_ID`, `TELEGRAM_CLIENT_SECRET`, `TELEGRAM_BOT_USERNAME` (display only),
   `BALE_BOT_TOKEN`, `BALE_BOT_USERNAME`, optionally `BALE_WEBHOOK_SECRET`. `TELEGRAM_BOT_TOKEN` is not needed. Restart (`docker compose up -d`).
4. Register the Bale webhook: `docker compose exec app php artisan messenger:webhook set` (`info` shows it with the secret hidden,
   `delete` removes it). The worker container must run (updates are queued).
5. Fallback without a webhook: `php artisan messenger:poll` (long polling with `getUpdates`; remove the webhook first with
   `messenger:webhook delete`; run it under a supervisor; `--once` fetches one batch).

### Privacy note

A verified phone number is stored on the account (and the messenger user id on `user_identities`) for one purpose: to recognise the same
person across Telegram, Bale and a previous sign-in and so avoid a second account. It is never shown to other users, never sent to a
third party and never logged in full (audit and logs hold a masked form). It stays for the life of the account, is part of "Download my
data" and is deleted with the account. Unlinking a messenger removes the identity row but keeps the verified phone on the account.
The bot flow's temporary request rows (including the phone while a request is open) are cleared when decided and deleted within an hour.
Telegram and Bale themselves learn that a person signs in to Pisheyar.

## Usernames and avatars

Every account must choose a **unique username** and may choose an **avatar**. It is the step right after the first sign-in (any method:
password, Google, Telegram, Bale), in fa and en, and editable later at `/account/profile`. Accounts that existed before are sent to the
picker at their next sign-in; in the device flow the user lands on the picker first and then **back on the `/device` approval step**.

**Username rules.** 3 to 20 characters, Latin letters, digits, `_` and `.`; it starts with a letter; no two symbols in a row. Stored as
typed (for display) plus `username_key`: lowercase, `.` and `_` removed, lookalikes collapsed (`0` is `o`; `1` and `i` are `l`), with a
**unique index on the key**. So `John_Doe`, `john.doe` and `j0hndoe` are one name, and two people choosing the same name at once cannot
both win: the second insert hits the index and gets "taken" (no 500). Reserved names (compared by key, so `adm1n` and `0ly` too): admin,
oly, support, moderator, root, api, www, help, system, official, team, staff, security, the site's own route names and more
(`App\Domain\Profile\Username`). Offensive terms go through the `TermScreen` port: the default `ConfiguredTermScreen` reads
`HUB_BLOCKED_USERNAME_TERMS` (comma separated, compared by key); the integrated app binds `UsernameTermScreen` (the staff-managed moderation term lists, plus the configured terms), so a name that matches a listed term is refused. The `ImageScreen` port stays on the policy screen (the scanner has no image check yet). Changing a username queues a scan of the profile. A change is allowed **once per 30 days**, the old name stays **reserved for its owner for 30 days**, and set and
change are written to the audit log (a pure case change of your own name is free). Availability is checked live
(`GET /account/profile/username-check?name=`, debounced, 40 a minute per user, signed-in only) and answers about usernames only, never about
emails or phone numbers.

**Apps.** Until a username is set, every authenticated API call except `/api/v1/me*` answers `403` problem+json with
`"error": "username_required"` and `"profile_url"`. `GET /api/v1/me` returns `username` (null until chosen) and `avatar_url`;
`PUT /api/v1/me/username` sets or changes it (`422` with `error`: `username_invalid`, `username_reserved`, `username_blocked`,
`username_taken`, `username_cooldown`). New device sign-ins always pass the picker first.

**Avatars.** One of 32 built-in icons (4 head shapes x 8 faces, drawn as simple SVG compositions in `AvatarPresets`: our own work, no
third-party artwork) on one of 10 background colours, or an upload, or the default generated initials. Uploads: JPEG, PNG or WebP,
at most 2 MB, identified by **content** (not extension or client MIME type), refused when animated (APNG, animated WebP) or when the
declared size exceeds 12 million pixels (checked on the header before any decoding: decompression-bomb guard), then decoded with GD,
rotated by EXIF, centre-cropped and **re-encoded as a 256x256 WebP**, which drops EXIF and every other metadata. Stored on the `local` disk
under `avatars/<random 32 hex>.webp`; served from `/avatars/<user id>?v=<version>` with `Cache-Control: public, max-age=31536000, immutable`
(the version changes with every avatar or name change), `nosniff` and a sandbox CSP. Production needs the PHP `gd` (WebP, JPEG) and `exif`
extensions: both are in `deploy/Dockerfile` and `tests/docker/Dockerfile`.

**Moderation.** The `ImageScreen` port decides `approved`, `pending` or `rejected` for each upload (the moderation work can bind an image
check such as an omni-moderation call). The default `PolicyImageScreen` follows `HUB_AVATAR_POLICY`: `auto` (default) approves at once;
`manual` keeps uploads **pending**: only the uploader sees the image (`/account/profile/avatar/preview`), everybody else gets the initials
avatar until a moderator approves it in Admin, Avatars (audit `user.avatar_approved` or `user.avatar_rejected`; a rejected image is deleted).
Deleting the account removes the file, the username and the identities.

## Storage format

Everything big is content-addressed and small rows point to it, so the database stays narrow.

- **Blobs**: `blobs(sha256, codec, size, data, refcount)`. Payload is canonical WebVTT (normalised newlines, sorted, trimmed)
  hashed *before* compression, then stored raw, gzip or zstd (whichever is smaller). A unique `(track, content_hash)` makes
  identical uploads free. Orphans (refcount 0 for 24 h) are purged nightly.
- **Revisions and forks**: a fork stores a cue-level delta against its parent (`CuePatch`: time offset `o`, kept prefix `p`/suffix
  `s`, changed cues `ch` or moved `m`), verified by re-applying before commit. A full snapshot is written every 8 generations or
  when the patch exceeds 40 % of the full size. The default revision of each track is reconstructed once and cached as a blob.
- **Fingerprints**: Chromaprint arrays are packed as little-endian uint32 and gzipped; only the first 180 seconds are kept (there
  is no middle window, which is a documented limit: videos with a different intro still match through the head offset search).
  `fingerprint_index` buckets by duration/2 s and checks neighbours; matching is the bit-error rate over time offsets and returns
  `shift_s`, the seconds to **add** to stored cue times.
- **Counters**: views and downloads go to `daily_counters` and are rolled up nightly into `video_stats`; hot rows are never updated per request.
- **Retention**: optional pruning of vote-less dead-end forks (`hub.content.compact_after_days`, off by default); tombstones in sync are compacted after 90 days.
- **Lists** use keyset pagination (cursor = last sort key + id), never OFFSET.

## Search and ranking

Documents are normalised (Persian and Arabic letter and digit forms unified, diacritics and ZWNJ handled, Latin lower-cased)
into `search_docs`; a strategy is chosen from the database engine: PostgreSQL `pg_trgm` GIN with word similarity, MySQL
FULLTEXT with the ngram parser, or a portable 3-gram table (SQLite, MariaDB). Results are ranked by

`score = relevance × (1 + w·ln(1 + popularity)) × quality × recency`

where quality is the Wilson lower bound of the star votes of the default revision (needs at least 3 votes, otherwise the original
is used), popularity is views/downloads, recency decays slowly. Candidates are capped at 300 per query and paged with a keyset
cursor. Responses include facets (language, kind, duration band), moment snippets (the matching cue with its start time, taken from
the packed cue starts), "did you mean" from a term table (edit distance), autocomplete, and are cached by content version with ETags.

## Sync protocol

Private, per-account sync of 13 collections (`vocabulary`, `known_words`, `review_log`, `bookmarks`, `notes`, `positions`,
`watch_time`, `playlists`, `sync_offsets`, `selected_forks`, `glossary_edits`, `subscriptions`, `settings`). Endpoints:
`POST /api/v1/sync/push`, `GET /api/v1/sync/pull?since=<server_seq>`, `GET /api/v1/sync/status` (see `hub/openapi.yaml`).

- Every record has a hybrid logical clock `hlc` (`%015d.%05d`, wall ms + counter) written by the device. **Last writer wins** by
  `(hlc, device_id)`; a deleted record is a tombstone with its own hlc, so deletes and edits merge deterministically.
- The server assigns a per-user monotonic `server_seq` under a row lock on `sync_counters`; clients pull everything after their
  last `server_seq`, so a device that was offline for weeks only fetches what changed.
- `review_log` is append-only (flashcard reviews are events, never overwritten).
- Pushes are idempotent (same record + hlc is a no-op) and retry-safe; a batch is at most 200 records, a record at most 64 KB, an
  account 50 MB. Keys that look like secrets (api keys, tokens) are rejected in `settings`.
- Tombstones older than 90 days are compacted; a device that has been away longer gets `full_resync_required` and re-uploads or
  re-downloads.
- Bodies may be gzip (`Content-Encoding: gzip`) both ways. Rate limit: the `sync` limiter per user.

## Private library

Per-account storage of a user's own subtitle tracks for **YouTube videos**, so a video translated on the desktop plays with the
same subtitles on the phone. It is separate from community sharing: nothing here is public, searchable or counted, and the
caller can only ever address their own rows (every query is scoped by the authenticated user id, so another user's data
answers 404 or is simply absent).

- Tables `private_videos` (metadata per `(user, yt_id)`) and `private_tracks` (one row per `(user, yt_id, lang, track_id)`,
  content = gzip of canonical WebVTT in a binary column; a private per-user copy needs no content-addressing or refcounts, and
  the rows vanish with the user through the foreign-key cascade).
- Writes are idempotent upserts decided by `(hlc, device_id)` (last writer wins). Each write takes the row lock on the user's
  `sync_counters` row, the same one the sync protocol uses, so writes of one user serialise and `server_seq` stays strictly
  monotonic. A track write also bumps its video, so one cursor (`GET /me/library?since=`) covers both.
- Limits: a track is at most 3 MB inflated WebVTT/SRT, `meta` at most 2 KB, 100 MB stored per account
  (`hub.library.quota_bytes`, error `quota_exceeded`). Rate limit: the `library` limiter (240 per minute per user and per address).
- Tombstones (`deleted: true`) are kept for 90 days and then compacted; a client whose cursor is older gets
  `full_resync_required: true` and pulls again from 0.

## Mobile client

Everything a phone app needs, in the order it needs it. The desktop app pushes the data described here; a phone reads it (and may
write back, for example the active track or the position). Machine-readable contract: `hub/openapi.yaml`.

### 1. Sign in (device flow, Bearer token)

1. `POST /api/v1/device/code` with `{"name": "Sajjad phone", "platform": "android"}` (platform: `windows|macos|linux|android|ios|web|other`)
   returns `{device_code, user_code, expires_in, interval, verification_uri}`. Show `user_code`, open `verification_uri`
   (`https://pisheyar.com/device`); the user signs in there (password, Google, Telegram or Bale) and approves the code.
2. Poll `POST /api/v1/device/token` with `{"device_code": "..."}` no faster than `interval` seconds: `202` (`error: authorization_pending`)
   keep waiting, `429` (`slow_down`) wait longer, `400` (`access_denied` or `expired_token`) stop, `200` returns
   `{access_token, token_type: "Bearer", device_id}` exactly once. Store the token in the platform keystore.
3. Send `Authorization: Bearer <access_token>` on every call below. The token expires after **90 days without use** and slides
   forward on use (once a day, server-side); there is no refresh endpoint. `401` means sign in again. `POST /api/v1/me/logout` revokes it.

The addresses are `https://pisheyar.com` first, then `https://pisheyar.yaadestan.ir` (API only, same paths) when Cloudflare is blocked.
Errors are `application/problem+json`: `{type, title, status, detail?, errors?: {field: [messages]}, error?: "quota_exceeded"}`.
Bodies may be gzip (`Content-Encoding: gzip` on requests, `Accept-Encoding: gzip` for responses).

### 2. Identity of a device and the clock stamp (HLC)

- `device_id`: a string that is stable per installation, 1 to 40 characters of `A-Za-z0-9._-` (for example `phone-` plus 8 random hex digits,
  generated once and stored). It is not the integer `device_id` of the token response.
- `hlc` (hybrid logical clock), always `%015d.%05d` = wall-clock milliseconds, a dot, a counter (`"001765700000123.00001"`).
  Keep the last stamp you issued or saw (`last`). To stamp a change at `now_ms`: if `wall(last) < now_ms` use `(now_ms, 0)`, else
  `(wall(last), counter(last) + 1)`. When you receive a stamp from the Hub (`hlc` in any response or pull), set `last = max(last, received)`.
  Stamps more than one day in the future are rejected (422), so a wrong phone clock is detected.
- Conflicts: the write with the greater `(hlc, device_id)` (string comparison, then device id) wins; equal stamps from the same device
  are a retry (`duplicate`). Every write below returns `result: accepted | duplicate | stale`; on `stale` the response carries the winner's
  `hlc` and `device_id`, so just pull and show the winner. Never retry a `stale` with a new stamp unless the user changed the data again.

### 3. The list "my translated videos" and subtitles

`GET /api/v1/me/library?since=<server_seq>&limit=100` (limit 1 to 200). First call `since=0`; store `cursor` and call again with it while
`has_more`; later, call with the stored cursor to get only what changed (including tombstones). If `full_resync_required` is true,
drop the local copy of the library and pull from 0.

```json
{
  "items": [
    {
      "yt_id": "dQw4w9WgXcQ",
      "server_seq": 41,
      "hlc": "001765700000000.00000",
      "device_id": "desk-3f9a1c2b",
      "deleted": false,
      "updated_at": "2026-12-15T09:30:00+00:00",
      "video": {
        "title": "Intro to Rust",
        "channel": "Rustacean",
        "duration_s": 612,
        "thumbnail_url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
        "languages": ["en", "fa"],
        "active": { "fa": "main" },
        "position_s": 312.4,
        "watched": false
      },
      "tracks": [
        { "lang": "en", "track_id": "main", "hlc": "001765700000100.00000", "device_id": "desk-3f9a1c2b", "deleted": false, "size": 5120,
          "meta": { "kind": "generated", "model": "whisper-large-v3-turbo", "provider": "local" }, "server_seq": 40, "updated_at": "2026-12-15T09:29:00+00:00" },
        { "lang": "fa", "track_id": "main", "hlc": "001765700000200.00000", "device_id": "desk-3f9a1c2b", "deleted": false, "size": 4980,
          "meta": { "kind": "translated", "model": "gemini-2.5-flash", "provider": "gemini", "mode": "llm", "cost": 0.002 }, "server_seq": 41, "updated_at": "2026-12-15T09:30:00+00:00" }
      ]
    }
  ],
  "cursor": 41,
  "has_more": false,
  "full_resync_required": false
}
```

- Build the list from items with `deleted: false`; remove an item when it arrives with `deleted: true`. `video` is null for a tombstone. A
  stub (a track arrived before any video write) has `video.title: null` and an all-zero `hlc`: show it by `yt_id` until the desktop writes the metadata.
- Which track to play: `video.active[lang]` names the `track_id` the user chose for that language (default `main`); fall back to any non-deleted track of the language.
  The thumbnail is always on `i.ytimg.com` or `img.youtube.com`. `position_s` and `watched` are the progress the desktop last wrote.
- Fetch a track: `GET /api/v1/me/library/videos/{yt_id}/tracks/{lang}/{track_id}` returns canonical `text/vtt; charset=utf-8` (UTF-8, `WEBVTT` header,
  `HH:MM:SS.mmm --> HH:MM:SS.mmm`, plain text without markup). Headers: `ETag` (content hash, send it back as `If-None-Match` for `304`), `X-Hlc`, `X-Device-Id`.
  `404` when absent or deleted. Re-download a track only when its `hlc` in the list changed. Languages are `fa`, `en` and `fa-yt` (YouTube machine translation).
  Play it with the YouTube player plus the cues (times are relative to the YouTube video; no shift is needed).
- Write back (optional, same rules as the desktop): `PUT /api/v1/me/library/videos/{yt_id}` with
  `{"device_id","hlc","deleted"?,"video":{"title","channel"?,"duration_s"?,"thumbnail_url"?,"languages"?,"active"?,"position_s"?,"watched"?}}` and
  `PUT /api/v1/me/library/videos/{yt_id}/tracks/{lang}/{track_id}` with `{"device_id","hlc","deleted"?,"content","meta"?}`. Each write replaces the whole video
  record (send every field you want to keep) and returns `{"result","server_seq","hlc","device_id"}` (tracks also `"size"`). `deleted: true` on a video tombstones it and
  every older track. Identifier rules: `yt_id` `^[A-Za-z0-9_-]{6,20}$`, `lang` `^[a-z]{2,3}(-[A-Za-z0-9]{1,8})?$`, `track_id` `^[A-Za-z0-9._-]{1,40}$`.
- Limits: track at most 3 MB, `meta` at most 2 KB without secret-looking keys, `languages` at most 8, 100 MB per account (422 with `error: "quota_exceeded"`),
  240 requests per minute (429 with `Retry-After`). Invalid content is 422 with `errors`.

### 4. Other private data the phone should read (sync collections)

`GET /api/v1/sync/pull?since=<cursor>&limit=<1..500>` returns changes of the private sync collections (cursor and `full_resync_required` as in
[Sync protocol](#sync-protocol)); push with `POST /api/v1/sync/push` (`Idempotency-Key` header required, at most 200 changes). Records are addressed by a v5 UUID the desktop derives from the natural
key, so devices meet on one record. The ones a mobile player cares about, with `video_ref = "yt:<video id>"` (only YouTube videos are synced):

| collection | data (extra fields may be present; ignore what you do not know) |
| --- | --- |
| `positions` | `{video_ref, position_s, watched, duration_s}` resume point; the library `video.position_s` carries the same for the list |
| `selected_forks` | `{video_ref, track: "subtitle:fa", revision_id}` the community revision the user picked |
| `bookmarks` | `{video_ref, position_s, label}` |
| `sync_offsets` | `{video_ref, lang, offset_ms}` subtitle delay to apply when playing that language |
| `glossary_edits` | `{video_ref, term, translation, keep}` |
| `vocabulary`, `known_words`, `review_log` | learning data (`word`, `translation`, `context`, scheduling fields; `known`; review events with `rating` 1 to 4) |
| `watch_time` | `{day, seconds}` per day and device; sum them |

A deleted record arrives with `deleted: true` and `data: null`.

### 5. Community content (public, no account needed)

`POST /api/v1/lookup` with `{"urls": ["https://www.youtube.com/watch?v=<id>"]}` returns `matches[].video.id`; `GET /api/v1/videos/{id}` lists its `tracks`
(`kind`, `language`, `default_revision_id`); `GET /api/v1/tracks/{track}` lists the fork tree with stars; `GET /api/v1/tracks/{track}/content?revision=<id>`
returns the WebVTT (default revision when omitted; `X-Revision-Id` names it). Prefer the private library for a person's own subtitles and fall back to these.
Only videos the owner shared (never the ones marked private) are in the community.

## Desktop client

The desktop app (`backend/pardeh/services/hub/`, UI in Settings, "Pisheyar account") is a client of this server. Everything works without
an account; signing in adds sync, sharing and community subtitles.

**Servers.** `brand.SERVERS`: `https://pisheyar.com`, then `https://pisheyar.yaadestan.ir` (API only). Each request tries the server the reachability
service (`services/reachability.py`) saw answer first, then the other. The only way to change them is the environment variable
`OLY_HUB_URL` (development; `https` or `http` on a loopback host only); no browser or API call can set an address, nothing is
fetched from a client-provided URL, redirects are never followed, TLS uses the OS trust store (`tls_context`), every call has timeouts,
retries are bounded with backoff and jitter, responses are size-capped and validated against schemas (`services/hub/schemas.py`).

**Account.** Device flow: `POST /device/code` (the app shows the code and opens `/device?code=...` in the browser), `POST /device/token`
polled at the Hub's interval until approved, `GET /me`. The token is kept in the private `secrets.json` (mode 0600, atomic write;
no OS keyring dependency is shipped), is never returned by any local API and never logged, and is only sent to the configured servers.
There is no refresh: the Hub slides the 90-day window on use; a `401` drops the token and the card says "sign in again". Sign-out calls
`POST /me/logout` (best effort) and keeps the local data; a *different* account starts from nothing (cursor, outbox and bookkeeping reset).

**Consent switches** (Settings, all on by default; signing in is the explicit step):

| switch | meaning |
| --- | --- |
| `hub_sync` | sync my data between my devices (private to the account) |
| `share_subtitles` | publish my generated subtitles to the community, except videos marked private; only changes made after sign-in are shared, never the past library |
| `hub_community` | look up community subtitles for YouTube videos (sends the video id to the Hub; skipped for private and do-not-sync videos) |

Per video (YouTube videos only): **private** = never shared with the community, **do not sync** = nothing about the video leaves this computer
(turning it on removes its library entry, tracks and records from the account). Private videos still sync to the account, so they play on the phone.

**What is synced.** Change capture is in SQLite triggers (`adapters/hub_schema.py`): a trigger marks a *scope* (a word, a video, a day) dirty in the
same transaction as the user's write, so a crash between write and push loses nothing. A run (job kind `hubsync`, dedupe key `hubsync`, plus a lock:
one at a time) does: collect (dirty scopes to stamped outbox rows; the stamp is the time of the edit), push (`POST /sync/push`, at most 200 records,
64 KB each, gzip, `Idempotency-Key` = hash of the batch, so a lost answer is replayed), pull (`GET /sync/pull`; each page and the cursor commit together),
then the library (`PUT /me/library/...`, `GET /me/library`) and the community upload. Merge rule: last writer wins by `(hlc, device_id)`; deletes are tombstones;
a local unsent change that is newer than a received one is kept. `full_resync_required` restarts the pull from 0 (records deleted elsewhere
and already compacted may linger locally). A received record whose video is not in this library waits (`hub_meta.applied = 0`) and is applied when the video appears.
Deleting a video locally never deletes its bookmarks, offsets, forks or glossary on other devices.

Scheduling: debounced on change (5 s of quiet, at most 60 s of waiting, 15 s between runs), every 5 minutes, paused while the Hub is unreachable (not a
failure), exponential backoff with jitter after failures, "Sync now" resets it. Failures show inline in the account card as a stable error code
(`hub_unreachable`, `hub_auth`, `hub_rejected`, `hub_quota`, `hub_schema`), never as toasts.

**Client data shapes** (record id = UUID v5 of `collection:natural key`; `video_ref` = `yt:<id>`, local-file videos are not synced):

| collection | natural key | data |
| --- | --- | --- |
| `vocabulary` | word, video, sentence | `word, lang:"en", translation, context, video_ref?, created_at` plus `sentence_fa, at_s, ease, interval_days, reps, due_at` |
| `known_words` | lemma | `word, lang, known:true` (removal = tombstone) |
| `review_log` | time + card | `card_id` (record id of the vocabulary record), `rating` = answer 0..3 plus 1, `reviewed_at`, `word` |
| `bookmarks` | video, at_ms | `video_ref, position_s, label` |
| `positions` | video | `video_ref, position_s, watched, duration_s` |
| `watch_time` | device, day | `day, seconds` per device and day (the app adds other devices' rows to its statistics) |
| `playlists` | source URL or name | `title, items:[{video_ref, title}], source_url?` (items of videos not in a library are dropped there) |
| `sync_offsets` | video, lang | `video_ref, lang, offset_ms` |
| `selected_forks` | video, lang | `video_ref, track:"subtitle:<lang>", revision_id, track_id` |
| `glossary_edits` | video, term | `video_ref, term, translation, keep` (only edited glossaries) |
| `subscriptions` | url | `kind, url, title, max_height, auto_subs, translate, paused` (a received one never backfills; only YouTube channel and playlist URLs are accepted) |
| `settings` | key | `key, value` for an allowlist (`SYNCED_SETTINGS` in `mappers.py`: language, subtitle and translation preferences, summary options; never paths, cookies, LAN, GPU or any key) |

`notes` is not used by the desktop. The private library carries tracks `en` and `fa` of kind `generated`, `translated`, `edited`, `uploaded` and `community`
(not YouTube's own captions) as `PUT /me/library/videos/{yt}/tracks/{lang}/main` with `meta {kind, provider, model, mode, cost, source:"oly-desktop"}`, and the list entry
(`title, channel, duration_s, thumbnail_url, languages, active, position_s, watched`) as `PUT /me/library/videos/{yt}`. Tracks other devices wrote are installed when this
computer has the video and no track of its own for that language (the user's own track is never overwritten); library tombstones never delete local subtitles.

**Sharing.** `POST /uploads` with `private:false`, `meta {model, provider, mode, cost}`, the watch URL, an `Idempotency-Key` of `video|lang|content hash`; only kinds
`generated, translated, edited, uploaded`; an edit of an applied community revision is uploaded with `parent_id` (a fork). Never for private or do-not-sync videos, never
when the switch is off. Community lookups: `POST /lookup` (url), `GET /videos/{id}`, `GET /tracks/{id}`, `GET /tracks/{id}/content?revision=`; the default revision
(highest rated) is preselected, the user picks another in the watch page, the pick is saved as `selected_forks` and `PUT /tracks/{id}/selection`.

**Tests.** `backend/tests/test_hub_sync.py` runs the client against an in-process fake Hub (`tests/fake_hub.py`: the protocol rules, idempotency keys,
failure injection). `tests/test_hub_integration.py` runs two desktops against a real local Hub and is skipped unless `OLY_HUB_IT_URL` and `OLY_HUB_IT_TOKEN` are set:

```
docker create --name oly-hub-it -p 18080:8000 -w /srv/hub -e APP_ENV=local -e APP_KEY=base64:$(head -c32 /dev/urandom | base64) -e DB_CONNECTION=sqlite \
  -e DB_DATABASE=/tmp/hub.sqlite -e SESSION_DRIVER=file -e CACHE_STORE=file -e PHP_CLI_SERVER_WORKERS=4 oly-hub-test \
  sh -c "touch /tmp/hub.sqlite && php artisan migrate --force && php artisan serve --host=0.0.0.0 --port=8000"
docker cp hub/. oly-hub-it:/srv/hub && docker start oly-hub-it        # copy, do not bind-mount: a Windows bind mount makes PHP 100x slower
docker exec oly-hub-it php artisan tinker --execute='$u=App\Models\User::forceCreate(["name"=>"IT","email"=>"it@example.com","password"=>bcrypt("x"),"email_verified_at"=>now()]); echo $u->createToken("it")->plainTextToken;'
OLY_HUB_IT_URL=http://127.0.0.1:18080 OLY_HUB_IT_TOKEN=<the token> python -m pytest tests/test_hub_integration.py
```

**Local API** (loopback only, `403 local_only` otherwise): `GET /api/hub/status`, `POST/DELETE /api/hub/signin`, `POST /api/hub/signin/open`, `POST /api/hub/signout`,
`POST /api/hub/sync`, `GET /api/hub/community/{video_id}`, `POST /api/hub/community/{video_id}/apply`; videos accept `private` and `no_sync` in `PATCH /api/videos/{id}`.

## Learning roadmaps

Curated learning paths for any subject (programming, design, science, music, business, languages...). A roadmap is a tree of
sections and lessons; a lesson is a YouTube video plus the Hub subtitle revisions chosen for it (English and Persian), optional
notes (safe Markdown with code blocks), practice text and resource links. Pages: `/learn` (Persian) and `/en/learn`.

### Who makes roadmaps

* **Official** roadmaps are made by admins in `/admin/roadmaps` and shown with the Pisheyar badge.
* **Community** roadmaps are made by any verified user in `/learn/my` with the same builder, shown with the author's avatar, name
  and a "Community" badge. Users cannot create categories (they can suggest one), cannot feature, and cannot touch other people's roadmaps.
* An admin can **promote** a community roadmap to official. It becomes admin-editable, keeps the original author credited
  (`created_by`, shown as "Originally by ...") and the promotion is audit-logged.
* Moderators can **hide/unhide** any roadmap (read-only otherwise); admins can also feature, promote and delete. Hidden, draft,
  unpublished and "category not published" roadmaps never appear anywhere (pages, search, suggestions, sitemap, API).

### Admin how-to (English)

1. **Categories**: Admin > Roadmaps > Categories. Create categories (Persian and English name, optional description). Drag them to
   reorder or nest them (unlimited depth); every row also has up/down/indent/outdent buttons for keyboard use. An unpublished category hides everything below it.
2. **Roadmap**: Roadmaps > New roadmap. Fill the titles, summary, level, hours (empty = sum of video lengths), cover image (https, or the first lesson's thumbnail), tags, category and prerequisites. Save.
3. **Sections and lessons**: add sections, then paste a YouTube link in a section's row; the title and channel come from YouTube oEmbed (duration too when `YOUTUBE_API_KEY` is set, otherwise type it). If the Hub knows the video, the current default English and Persian subtitles are pre-selected.
4. **Subtitles**: open "Edit lesson". For each language pick any visible Hub revision (yours or users'); the play button previews its first cues. A lesson whose chosen revision was hidden or deleted by moderation is served with the best visible revision of that language and is marked with a warning in the editor.
5. **Order**: drag sections and lessons (lessons may move between sections) or use the arrow buttons. Saved immediately.
6. **Preview** shows the page exactly as visitors see it (never indexed). **Publish** needs at least one lesson. **Duplicate** copies a roadmap as a draft.
7. Two admins editing the same roadmap: every save carries the roadmap's version; the second one gets "Someone else saved this roadmap" and nothing is overwritten. Reload and re-apply.
8. **Synonyms**: Roadmaps > Synonyms, one group per line (`javascript, js, جاوااسکریپت`). Built-in groups cover common technical terms.

### راهنمای مدیر (فارسی)

۱. **دسته‌ها**: مدیریت > مسیرها > دسته‌ها. دسته بسازید (نام فارسی و انگلیسی) و با کشیدن یا دکمه‌های ↑ ↓ → ← ترتیب و تو در تویی را تغییر دهید (عمق نامحدود). دستهٔ منتشرنشده همهٔ زیرمجموعه‌اش را پنهان می‌کند.
۲. **مسیر**: مسیر جدید را بسازید؛ عنوان، خلاصه، سطح، ساعت، برچسب‌ها، دسته و پیش‌نیازها را پر کنید.
۳. **بخش و درس**: بخش اضافه کنید و پیوند یوتیوب را در ردیف بخش بچسبانید. عنوان از یوتیوب خوانده می‌شود. اگر هاب زیرنویس آن ویدیو را دارد، زیرنویس پیش‌فرض فارسی و انگلیسی خودکار انتخاب می‌شود.
۴. **زیرنویس**: در «ویرایش درس» برای هر زبان یکی از نسخه‌های هاب (از خودتان یا کاربران) را انتخاب کنید و با دکمهٔ پخش چند خط اول را ببینید. اگر نسخهٔ انتخابی توسط مدیریت پنهان یا حذف شود، بهترین نسخهٔ قابل‌نمایش جایگزین می‌شود و درس در ویرایشگر با هشدار علامت می‌خورد.
۵. **پیش‌نمایش** صفحه را مثل بازدیدکننده نشان می‌دهد. **انتشار** دست‌کم یک درس می‌خواهد. **تکثیر** یک پیش‌نویس تازه می‌سازد.
۶. اگر دو مدیر همزمان یک مسیر را ویرایش کنند، دومی پیام «شخص دیگری ذخیره کرده است» می‌گیرد و چیزی بازنویسی نمی‌شود.
۷. **مترادف‌ها**: هر خط یک گروه (`پایتون, python`).

### Limits and safety for community roadmaps

Configured in `config/roadmaps.php`: at most 30 roadmaps per user, 80 lessons and 20 sections per roadmap, 3 publish actions per rolling 24 hours (counted from the audit log), and a new account waits 24 hours before its first publish. Publishing also passes the Kelid puzzle when the admin enabled `captcha.costly`. All text is checked by the moderation seam (`App\Domain\Roadmaps\RoadmapModeration`: `allow`, `hold` takes a live roadmap offline for review, `reject` refuses the change); the default implementation allows everything and the moderation module rebinds it. Markdown is rendered with raw HTML stripped, images dropped and only `https` links kept (`rel="nofollow ugc noopener"`); code blocks render LTR inside RTL text. After a first publish the `RoadmapPublished` event is dispatched (author, origin) for the contributor leaderboard.

### How search works

Same engine for pages, API and suggestions (`App\Domain\Roadmaps\RoadmapSearch`), no external service and no ML model:

* **Normaliser** (index and query alike): Arabic ي/ك/ة to Persian, tatweel and diacritics removed, ZWNJ joined *and* indexed spaced (so `نرم‌افزار`, `نرمافزار` and `نرم افزار` match), Persian/Arabic digits to ASCII, `اا` to `ا`, lowercase, `c++`/`c#`/`.net`/`node.js` kept as `cpp`/`csharp`/`dotnet`/`nodejs`.
* **Index**: one `roadmap_search` row per roadmap; PostgreSQL stores generated `tsvector` columns (`simple` configuration: title weight A, tags and category names B, summary C, description D, step titles ranked separately) with GIN indexes, plus a `pg_trgm` GIN index on title + tags + step titles. `pg_trgm` is enabled by the migration (`CREATE EXTENSION IF NOT EXISTS pg_trgm`, a trusted extension); `unaccent` is not needed. Other engines (SQLite in development) use a PHP scorer over the same rows.
* **Query**: words are AND-ed with the last word as a prefix; each synonym group that matches the query (built-in plus the admin list, fa and en) adds a rewritten variant. A roadmap is a candidate when the full-text query matches or its trigram word similarity is at least 0.45 (typos, partial words).
* **Ranking**: `0.40 title/tags/summary rank + 0.05 step-title rank + 0.25 trigram similarity + 0.20 query coverage`, plus small bonuses: featured 0.06, level match 0.05 (from the `level` filter or words like "beginner"/"مبتدی"), popularity 0.05 (log of learners), official 0.04. Relevance dominates.
* **Few results** (under 3): "did you mean" (nearest vocabulary word by trigram similarity) and related roadmaps (shared tags, same or sibling category, similar titles) are shown first. Related roadmaps also appear on every roadmap page.
* **Suggestions** `/learn/suggest?q=`: debounced in the browser (200 ms, stale responses ignored), rate limited (40/min/IP), cached 60 s.
* **Seam for embeddings**: `RoadmapSearch::semanticScores()` returns `[]` today; a later implementation can return `roadmap_id => 0..1` and it is blended with weight 0.10.

### Progress

Signed-in visitors mark lessons done (checkbox / button). Pages stay anonymous and cacheable; `learn.js` calls `/learn/me/state` and `/learn/me/progress` (session, never cached) and fills rings and checks. Writes are idempotent (one row per user and lesson) and ordered by the client timestamp `ts`, so a late offline write never overrides a newer one. `learners_count` (users with at least one finished lesson) is the "N learning" figure and feeds popularity. The "For you" tab ranks roadmaps by shared tags and categories with what the user already learns.

### API (`/api/v1`, see `openapi.yaml`)

| Endpoint | Auth | Purpose |
| --- | --- | --- |
| `GET /roadmaps/categories?lang=` | none | category tree with counts |
| `GET /roadmaps?q=&tab=&origin=&level=&category=&lang=&cursor=&limit=` | none | list / search (with `suggestion` and `related` for few hits) |
| `GET /roadmaps/suggest?q=` | none | instant suggestions |
| `GET /roadmaps/{slug}` | none | detail: sections, lessons, chosen `track_id`/`revision_id` per language, prerequisites, similar |
| `GET /me/roadmaps/progress?ids=&roadmap=` | bearer | done/total per roadmap and finished step ids |
| `PUT /me/roadmaps/steps/{step}/progress` | bearer | idempotent mark done / not done (`ts` orders writes) |

Every card has `origin` (`official` or `community`) and `author` (set for community and promoted roadmaps). Subtitle text is fetched with the existing `GET /tracks/{track_id}/content?revision={revision_id}`.

### Community features on roadmaps (integrated)

Roadmaps are a subject of the social module (see "Social module"): likes, saves, comments, notifications, reports, the moderation scanner and the leaderboard all work on them.

* **Pages stay cacheable.** `/learn` pages carry no session. Counts and the comment thread are rendered for everybody; `learn.js` asks `/learn/me/state` (which now also returns the visitor's own `marks` for the roadmaps on the page, one query) and then sends likes and saves to `POST /community/mark` with the CSRF token it received, and reveals the hidden comment form (`POST /community/comment`). Without JavaScript the buttons lead to the sign-in page. A late answer never overwrites a newer click (per-button sequence number).
* **Author.** Community and promoted roadmaps show the author's **username** and avatar (`/avatars/{id}`). The API card has `author.username`, an absolute `author.avatar_url` and `counts` (`likes`, `saves`, `comments`).
* **Moderation.** `RoadmapModeration` is bound to `ScannerRoadmapModeration`: the staff-managed term lists run over every piece of author text. A match in the automatic-hide band (weight 3 by default) is refused (`rejected`), any other match holds the roadmap for review (`held_for_review`, or unpublishes a live one after an edit). The queued scanner (`ScanContent`, type `roadmap`) then adds the optional AI layers and flags or auto-hides. Staff reach roadmaps in `/admin/content?type=roadmap` and the review queue; reports use `reports.roadmap_id`. **One hide path:** the moderation module calls `RoadmapBuilder::hide()`, the same code behind the roadmap editor's own hide button, so the flag, audit record (`roadmap.hide`) and leaderboard update are written once. Deleting removes the roadmap's reactions, counters, comments and notifications too.
* **Leaderboard.** `RoadmapPointsSource` implements `App\Social\RoadmapSource`. Every roadmap change (publish, edit, unpublish, hide, delete) and every learner transition (nothing to started, started to completed, and back) dispatches `RoadmapChanged`; `RoadmapPublished` is handled the same way. The handler recomputes that roadmap's ledger rows in one transaction, so it is idempotent: repeated or concurrent events converge on the same rows. Ticking more lessons of an already started roadmap does not dispatch anything. Only community roadmaps and promoted ones (credited to their author) earn points; the Pisheyar team's official roadmaps do not.

## Privacy

- The desktop app works fully without an account. The Hub stores only what a person chooses to share (subtitle uploads,
  votes, playlists) or sync (the collections above).
- **Private library vs community sharing** are two separate things. Sharing (`POST /uploads`) publishes subtitles for everyone
  and never includes videos marked private. The private library (below) holds a person's own subtitle tracks for their own
  devices: owner only, never listed, searched or served to anyone else, and it **includes videos marked private** (private
  means "not shared with the community", not "never leaves the computer"). A per-video "do not sync" choice on the desktop
  keeps even that off the Hub. The library is part of "Download my data" and is deleted with the account.
- **No third-party requests** from the website: fonts, scripts, icons and the captcha are self-hosted; the CSP is
  `default-src 'self'` with no inline scripts or styles. No analytics, no cookies on public pages.
- **Export**: Account, "Download my data" (or `GET /api/v1/me/export`) streams everything the Hub holds as JSON.
- **Delete**: Account, delete (password required). Contributions are either anonymised (kept under a placeholder user) or removed
  where others do not depend on them; votes are retracted so scores stay correct; forks others built on stay, anonymised.
- Client IP addresses appear only in short-lived rate-limit counters and the admin audit log.
- **Telegram and Bale sign-in** store a verified phone number and the messenger user id on the account, only to avoid duplicate
  accounts (see "Telegram and Bale sign-in"); the phone is part of the export and removed with the account.

## Outbound connections

The origin makes these HTTPS requests (allow them in an egress firewall if you have one): `api.github.com` and
`github.com` / `objects.githubusercontent.com` (release sync, optional mirroring), `www.cloudflare.com` (`/ips-v4`, `/ips-v6`,
weekly), `accounts.google.com`, `oauth2.googleapis.com`, `www.googleapis.com` (only if Google sign-in is on), `oauth.telegram.org` (Telegram sign-in), `tapi.bale.ai` (Bale sign-in), and your SMTP host.
Every call has a timeout; failures keep the last known data and are retried by the scheduler.

## Admin

`/admin` (staff only; admins and moderators need TOTP two-step verification and re-enter their password for sensitive actions such as publishing,
settings, roles, bans, pins). Everything is bilingual (fa/en) and every change is recorded in the audit log with who, what, before and
after:

- **Landing content** (fa and en): JSON editor with validation, draft, preview exactly as visitors see it, publish (invalidates cached pages).
- **Settings**: site and organisation names, repository URL, contact, social links, sign-up on/off, Google on/off, leaderboard,
  Kelid per action and difficulty, platform visibility, mirror toggle, extra `robots.txt` and `llms.txt` text.
- **Downloads**: sync from GitHub, pin or hide a release, show/hide and mirror each file (a mirror is verified against SHA256 first).
- **Users**: search, roles (user, moderator, admin; the last admin cannot be demoted), bans (revoke all tokens and sessions).
- **Moderation**: content browser, review queue (user reports and automatic flags), term lists; see "Content moderation".
- **Audit log**.

Not yet in the admin (open items): per-page SEO overrides, media upload with responsive variants (screenshots are served as the
supplied WebP), rate-limit editing (limits are in `config/hub.php`), mail settings (use `.env`).

## Content moderation

Staff keep the public Hub clean from `/admin`: a content browser, a review queue that merges user reports with automatic flags,
and editable term lists. Detection only ever **suggests**; people decide. Nothing is deleted automatically.

### What is moderated, and what never is

Only **public** items: videos (title, channel), subtitle and summary revisions (cue text), playlists (title, description, item
titles), published learning roadmaps (all author text; drafts are private), comments and public profiles (username, account name). The private library (`/me/library`, `private_videos`, `private_tracks`) and sync data
(`/sync`, `sync_records`) are private user data: they are **never scanned, listed, shown or moderated**. The scanner has loaders
for exactly the public types in `Subjects`, the queue job and the rescan command refuse any other type, and a test pins this.

### Content browser (`/admin/content`)

Tabs for videos, revisions, playlists and profiles with search, status filter (all, visible, hidden, flagged) and pagination;
detail pages (revisions show a readable cue preview; videos show tracks, revisions and cached YouTube metadata). Actions:
hide, restore, dismiss flags (moderators and admins); **delete permanently** (admins only, recent-password confirmation, a
reason is mandatory). Deleting a revision first rewrites its forks as full snapshots, so no fork loses text. Bulk actions
(up to 100 items) show a confirmation page first; delete has its own admin-only route. Every action is written to the audit log.
Hiding bumps the site content version, so public pages, API detail endpoints and **search results (cache key includes the
version)** drop the item immediately. The API list endpoints carry `s-maxage=30` for Cloudflare, so an edge may still serve a
list for up to 30 seconds; web and admin pages are `private, no-store`.

### Detection

A queued job (`ScanContent`, queue `MODERATION_QUEUE`/default) runs after every create/update of public content (new revision,
video, playlist, new or renamed account). `php artisan moderation:rescan` scans everything in batches.

| Layer | When | What it finds |
| --- | --- | --- |
| 1. Term lists | always on | adult, political, irrelevant (spam, ads, scams, gibberish; never "not about language learning", users may share any subject) in fa and en |
| 2a. OpenAI moderation | `MODERATION_OPENAI_KEY` set | sexual content, hate, harassment, violence |
| 2b. AI classifier | `MODERATION_LLM_*` set | political, spam/irrelevant (text that is junk or does not belong to its video; any ordinary subject is fine), adult |
| 3. YouTube metadata | `YOUTUBE_API_KEY` set | category (News & Politics, Activism), age restriction; made-for-kids is shown in the detail page |

**Layer 1** normalises text before matching: Arabic yeh/kaf/heh to Persian, diacritics, ZWNJ and other invisible characters and
tatweel removed, Persian/Arabic digits to ASCII, letters spread with spaces/dots/dashes ("s e x", "پ.و.ر.ن"), stretched letters
("seeex") and leetspeak ("p0rn"). Matching is on **whole words** (plus common suffixes such as `ها`, `s`), so "Essex", "Scunthorpe"
or "پورنگ" do not hit. A category scores `1 - product(1 - w)` over distinct matched terms (weights weak/normal/strong =
0.35/0.65/0.9); items at or above `MODERATION_MIN_SCORE` (0.5) get a flag with the matched terms and snippets as evidence.

**Layers 2 and 3** are off unless configured, can be switched off per layer in the panel, and degrade gracefully: every call has a
timeout (`MODERATION_TIMEOUT`, 8 s), bounded retries with exponential backoff and jitter, a **circuit breaker** (5 failures opens it
for 5 minutes) and a **daily budget** (`MODERATION_DAILY_BUDGET` calls per provider, enforced by one atomic conditional update). If
a layer is unavailable the scan keeps the layers that answered; its signature records which layers answered, so
`moderation:rescan` completes the item later. OpenAI's moderation endpoint (`omni-moderation-latest`) is documented by OpenAI as
free to use; check the current terms before relying on it. The LLM answer is only read as numbers (0 to 1), so text injected into
subtitles cannot trigger any action.

**Privacy: what leaves the server.** Only public text, bounded to `excerpt_chars` (3,600): the title plus three evenly spaced
samples of the cues (or the playlist text, or the display name). No emails, ids, IP addresses or private data. OpenAI receives it
for layer 2a; your `MODERATION_LLM_BASE_URL` provider receives it for 2b; Google receives only the public YouTube video id for
layer 3. Leave the keys empty to keep everything on the server.

**Flags.** One row per item, category, source and content hash (`moderation_flags`, statuses open, confirmed, dismissed,
auto_hidden). A re-scan of the same content under the same rules and layers does nothing; dismissed or confirmed flags are
human decisions and are not re-raised for unchanged content; flags of changed content, or no longer found after a rule edit, are
closed by the system (`superseded`). Automatic hide is **off by default**: in Term lists the admin can turn it on and set the
threshold (0.5 to 1, default 0.9); only **adult** findings at or above it hide the item (status auto_hidden); everything else goes
to the queue.

### Review queue (`/admin/reports`)

User reports and automatic flags merged per item, sorted by severity (flag score, or 0.4 plus 0.1 per report), filterable by
category and type, with quick actions: hide/restore, dismiss, and for admins delete and ban uploader. Keyboard: J/K move, H hide,
D dismiss, O open. Reasons: wrong, irrelevant, political, adult, spam, copyright, offensive, other. API: `POST /api/v1/reports`
takes `revision_id`, `video_id`, `playlist_id` or `profile_id`; a repeat by the same user is merged (counted in `repeats`).

### Tuning (admins)

`/admin/moderation/terms`: terms per category with language and weight (weak/normal/strong), enable/disable, delete, bulk import
(`term|weight` per line). Every edit bumps the **rules version**, writes the audit log (before/after) and makes the next rescan
re-evaluate existing content. Thresholds and the three optional layers are on the same page.

### Rescan command

```bash
php artisan moderation:rescan                       # everything not yet scanned under the current rules and layers
php artisan moderation:rescan --type=revision --batch=100 --sleep=100 --limit=5000
php artisan moderation:rescan --force --from=12000  # rescan all, continuing after id 12000
php artisan moderation:rescan --dry                 # count only
```
It is resumable (finished items are skipped, so just run it again), pauses between items (`--sleep` ms) for low load, never stops on a
bad item, and refuses to run twice at once (cache lock). Run it after changing term lists or enabling a layer.

### Environment keys

`MODERATION_OPENAI_KEY`, `MODERATION_OPENAI_BASE_URL`, `MODERATION_OPENAI_MODEL` (default `omni-moderation-latest`),
`MODERATION_LLM_BASE_URL`, `MODERATION_LLM_KEY`, `MODERATION_LLM_MODEL` (any OpenAI-compatible chat API, for example OpenRouter),
`YOUTUBE_API_KEY`, `MODERATION_TIMEOUT`, `MODERATION_DAILY_BUDGET`, `MODERATION_MIN_SCORE`. Run a queue worker for the scan job.

### Races and failures

Two moderators on one item: every action locks the item row and carries the state the moderator saw (`expected_hidden`); the second
gets "another moderator changed this item" and nothing is repeated or undone. Jobs are idempotent and never overlap per item. A scan
result is written under the item's row lock only if the content hash is still the one that was scanned (otherwise it is dropped as
stale). Provider outages degrade to the remaining layers; the rules version is bumped atomically.

## Community pages

Public, server-rendered pages for the shared subtitles, summaries and playlists: Persian at `/community`, English at `/en/community`, in the landing design, responsive down to 360 px, with canonical and hreflang tags and entries in `sitemap.xml` (the two fixed pages plus the newest 5,000 visible videos, playlists and contributors). robots.txt keeps `/community/saved`, `/community/notifications` and `/community/report` out of search.

| Page | URL (prefix `/en` for English) |
|---|---|
| Explore feed (tabs For you, Latest, Top this week, Following; filters q, language, tag) | `/community` |
| Video (all its tracks and revisions) | `/community/video/{id}` |
| Revision (cue preview, download, star, fork, comments) | `/community/revision/{id}` |
| Playlist | `/community/playlist/{id}` |
| Contributor profile (avatar, bio, counts, points breakdown, activity) | `/community/u/{username}` (the numeric id also works) |
| Followers and following of a member (30 per page, keyset) | `/community/u/{username}/followers`, `/community/u/{username}/following` |
| Leaderboard | `/community/leaderboard` |
| Saved, notifications (signed in only) | `/community/saved`, `/community/notifications` |

**Use it.** Every revision can be downloaded as `.vtt` or `.srt` (`/community/revision/{id}/download.vtt|srt`). The desktop app registers no URL scheme (the `oly://` URIs in docs/mcp.md are MCP resources, not links), so "Open in Pisheyar" shows the steps (download, then open the file next to the video in the app) instead of a link that would fail.

**Who may act.** Reading is public. Star (the VoteService rules: not your own, verified, not banned), fork (opens an editor prefilled with the revision, saved as a child revision), like, save, follow and comment need a verified, not banned account (the same "contribute" rule as uploads). Accounts younger than `social.new_account_days` solve the Kelid puzzle to comment. The account page has a "My shared work" panel with the public page link, unshare (delete an own playlist, or remove an own leaf revision that has no forks or votes and is not the default) and the profile bio.

**Reports.** A button on every public item (revision, video, playlist, profile, comment, roadmap). Reasons: wrong or poor translation, irrelevant, political, adult, spam, copyright, offensive, other. Signed-in users report directly; anonymous visitors solve the Kelid puzzle. Rate limit: `social.report_rate` per hour. A second report of the same item by the same user (or the same hashed address when anonymous) only raises its `repeats` counter. The answer is the same neutral "thank you" whether or not the item still exists. Reports land in the same review queue as automatic flags (`/admin/reports`).

**What never appears.** Hidden or deleted revisions, items of hidden videos, content and profiles of banned users, profiles hidden by staff (`hidden_profiles`), and hidden or deleted comments. One definition, `App\Social\Visibility`, is used by the feed, profiles, sitemap, leaderboard and every action. Private library and sync data (`private_videos`, `private_tracks`, `sync_records`) has no table in any community query and is never shown, scanned or moderated. Pages that vary by user (signed in) are `private, no-store`; anonymous pages are cacheable. Thumbnails are loaded from `i.ytimg.com` (YouTube) with `referrerpolicy="no-referrer"`; no other third party is contacted, and no script or font is loaded from outside.

Without JavaScript everything works through plain forms and the "show more" link. With it, likes, saves and follows update in place and the feed scrolls on.

## Social module (`App\Social`)

A small generic layer so any feature can get reactions, comments, follows and notifications without new tables. Subjects are polymorphic (`subject_type`, `subject_id`). Tables: `social_marks` (likes and saves), `social_counters` (denormalised counts), `social_comments`, `social_follows`, `social_notifications`, `social_profiles` (bio), `social_points`, `social_leaderboard`.

**Attach a new subject type** (for example roadmaps):

1. Implement `App\Social\Attachable` (see `App\Social\Subjects\Content` for the built-in revision, playlist, video and profile types): whether an id is publicly visible, its owner, its URL and title.
2. Register it in a service provider (see `App\Providers\SocialServiceProvider`): `Registry::register('roadmap', new RoadmapSubject)`.
3. Use the services: `Marks::set($user, 'like'|'save', $type, $id, $on)` (states the wanted end state, so double clicks, retries and two tabs end the same), `Comments::add/edit/delete/page`, `Follows::set`, `Counters::many($type, $ids)` to read counts.
4. In Blade use the components in `resources/views/components/social` (`x-social.actions`, `x-social.comments`, `x-social.report`, `x-social.share`, `x-social.avatar`). The endpoints (`POST /community/mark`, `/community/comment`, `/community/report`, ...) accept the types listed in `CommunityActions` (`MARK_TYPES`, `COMMENT_TYPES`); add the new type there and the labels in `lang/*/community.php`.
5. For moderation, add the type to `App\Domain\Moderation\Subjects` (table and loader) so the scanner, review queue and hide/delete cover it.

**Counters** are bumped only when an `insertOrIgnore` or `delete` really changed a row, in the same transaction, so concurrent toggles cannot drift; comment counts are recounted from the visible rows. **Comments** are public text: each one is queued for the moderation scanner, can be reported, and moderators can hide or delete it; replies are one level deep; an identical comment by the same user within a minute is treated as a double submit. Rate limits: `social` (marks, follows), `community-comments` (`social.comment_rate`), `community-report`. **Notifications** (like, reply, comment, follow) are stored per user and shown at `/community/notifications` (bell in the community bar).

**Feed.** `Feed::page($tab, $viewer, $page, $filters)`: `latest` newest first; `top` by engagement over seven days; `following` only followed contributors; `for_you` mixes followed authors, recency (half life `social.feed.half_life_days`) and engagement from the newest `social.feed.candidates` items, cached for a minute per viewer. Pagination is by server page, so it works without JavaScript. Trending tags are hashtags found in recent comments and playlist titles, cached for ten minutes. Public names are **usernames** (`App\Social\Name`: the username, and the account name only for accounts that have not chosen one); avatars come from the profile work (`/avatars/{id}?v=`: preset, approved upload or initials).

## Following members

Members follow each other (`Follows`): a follow states the wanted end result (insert-or-ignore in one transaction with the counters `followers` of the target and `following` of the follower, so a retry, a double tap or two tabs cannot drift and the lists never count rows). Not yourself; only visible members (not banned, profile not hidden). A follow notifies the target once.

* **Web:** follow buttons on profiles and on the lists `/community/u/{username}/followers` and `/following` (30 per page). The lists are paged by **keyset** `(created_at, id)` with an opaque `?after=` cursor, newest first, so deep pages cost the same as the first and a follow between two page loads neither repeats nor skips a row. Banned members and hidden profiles are filtered in SQL.
* **API (bearer):** `POST` and `DELETE /api/v1/users/{username}/follow` (idempotent, answer `{is_following, followers}`; `404` for unknown, banned or hidden members, `403` for yourself), `GET /api/v1/users/{username}/followers` and `/following` (public, `?cursor=&limit=`, answer `{items, next}`), and `GET /api/v1/me/feed?tab=following|latest|top|foryou&page=`. Every user object carries `username`, `name`, `avatar` and `is_following` (one batched query per page). The username in the path ignores case, `.`, `_` and lookalikes, like the uniqueness key.

## Performance rules for the community and roadmap pages

Pages load counters, the viewer's marks, authors, follow state and thumbnails with one query each per page (no N+1); counts are stored (`social_counters`, `roadmaps.learners_count`) and never `COUNT(*)` on a hot path, including the profile's followers and following. Indexes for the hot queries: `social_follows (followee_id, created_at, follower_id)` and `(follower_id, created_at, followee_id)`, `social_comments (subject_type, created_at)`, `social_notifications (user_id, created_at)`, `votes (updated_at)` and `roadmap_progress (roadmap_id, done, user_id)`. `tests/Feature/QueryBudgetTest.php` fails when the query count of the community feed, a profile, the roadmap pages or the leaderboard grows with the amount of data.

## Leaderboard

Top producers for the Tehran day, week (Saturday to Friday), Solar Hijri month and all time, at `/community/leaderboard` and `GET /api/v1/leaderboard?period=day|week|month|all` (public; `GET /api/v1/me/leaderboard` returns the caller's own row). Each row has rank (ties share), avatar, name, points, a breakdown (subtitles, roadmaps, stars) shown in a tooltip and on the profile, and a trend arrow against the previous period. The page shows the signed-in user's own rank. While nobody has points it shows an honest empty state; nothing is seeded.

**What counts as production** is defined in one place, `config/social.php`:

| Event | Points (default) |
|---|---|
| Publish a subtitle | 3, plus 1 per about 50 cues up to 5, times the language weight (fa and en 1.0, others 0.7) |
| Publish a summary | 4 |
| Your fork becomes the track default | 8 |
| Somebody else rates your revision 4 or 5 stars | 1 |
| Somebody else likes your revision | 1 |
| Publish a roadmap | 5 plus 1 per real lesson (up to 20) |
| Another user starts or completes your roadmap | 1 or 3 |
| Somebody else likes or saves your roadmap | 1 each |

Caps (per Tehran day, applied at aggregation): 12 subtitle points per user per video, 30 star and like points, 40 roadmap points. Reactions by the author never count. Hidden or deleted revisions, hidden videos, banned users, staff-hidden profiles and invisible roadmaps are excluded when the board is computed, so restoring content brings its points back.

**How it is computed.** Events write an idempotent ledger row (`social_points`, unique per user, kind, item and causer) as they happen. `social:aggregate` (scheduled every ten minutes, plus a nightly `--rebuild --days=3` that recomputes the ledger from revisions, votes, likes and roadmaps) aggregates the ledger into `social_leaderboard` per period; a period is deleted and written again in one transaction under a lock, so repeats are harmless. A cheap live update queues one aggregation at most every `social.aggregate_every_seconds` seconds. Pages and the API only read the stored table.

**Roadmaps.** The leaderboard talks to roadmaps through `App\Social\RoadmapSource` (`published`, `learners`, `visibleIds`), bound to `App\Domain\Roadmaps\RoadmapPointsSource`, and the `App\Social\Events\RoadmapChanged` event (see "Community features on roadmaps"). To connect another feature the same way:

1. Bind the interface in a provider (done for roadmaps in `RoadmapsServiceProvider`).
2. Dispatch `RoadmapChanged($roadmapId)` when a roadmap is published, edited, hidden, unpublished or deleted, and when a learner starts or completes it (or call `Points::roadmap($id)` directly).
3. Register an `Attachable` (done: `RoadmapSubject` in `SocialServiceProvider`), add the type to `MARK_TYPES` and `COMMENT_TYPES` in `CommunityActions` and to `App\Domain\Moderation\Subjects` (done for `roadmap`).
4. Roadmap cards in the community feed are not built: `Feed` lists subtitle revisions only; roadmaps have their own `/learn` pages.

## Privacy of the community features

Public pages show the public display name, a generated avatar and what the user chose to share. Reports store a keyed hash of the address (not the address) for deduplication. Comments and reports go through the same moderation layers as other public text (see Content moderation). Feed thumbnails come from YouTube's image host.

## CI steps

No workflow file is committed (another agent owns `.github/`). A suitable pipeline: `composer install`, `vendor/bin/pint --test`,
`vendor/bin/phpstan analyse`, `vendor/bin/phpunit` on SQLite, plus `hub/tests/db.sh pgsql` and `mysql` for the engine-specific
suites; then `bash hub/deploy/deploy.sh` from a runner that has the server's ssh key.

## Third-party notices

- Laravel, Sanctum, Socialite (MIT). Vazirmatn font (SIL OFL 1.1).
- `public/assets/qrcode.js`: qrcode-generator 1.4.4 by Kazuhiko Arase (MIT), used for the Bale sign-in QR code.
- Kelid captcha (`TejaratShayan/Kelid`, the project owner's own work): web element `kelid.min.js` self-hosted, PHP package when published.
- The landing's 3D/scroll motion uses plain CSS transforms and a small script; `gsap`, `lenis` and `three` are **not** shipped yet
  (planned polish; they would be bundled locally with their licences listed here).

---

## راه‌اندازی روی سرور موجود (فارسی)

مقصد همان سرور مشترک است که Caddy پورت‌های ۸۰ و ۴۴۳ را دارد. Hub هیچ پورتی روی میزبان باز نمی‌کند و به پشته‌های دیگر دست نمی‌زند.
همهٔ مراحل از کامپیوتر خودتان اجرا می‌شوند (Git Bash یا WSL):

1. `bash hub/deploy/detect.sh` فقط می‌خواند و چیزی تغییر نمی‌دهد.
2. `bash hub/deploy/install-coexist.sh` پوشهٔ `/opt/oly` و فایل `.env` با کلید و گذرواژهٔ تصادفی می‌سازد.
3. در `/opt/oly/.env` تنظیمات ایمیل (و در صورت نیاز کلیدهای Google) را بنویسید. برای ورود با تلگرام و بله بخش «Telegram and Bale sign-in» را ببینید: متغیرهای `TELEGRAM_CLIENT_ID`، `TELEGRAM_CLIENT_SECRET`، `TELEGRAM_BOT_USERNAME`، `BALE_BOT_TOKEN`، `BALE_BOT_USERNAME` و سپس `php artisan messenger:webhook set`.
4. `bash hub/deploy/deploy.sh` تصویرها را روی کامپیوتر شما می‌سازد، به سرور می‌فرستد، پیش از مهاجرت پشتیبان می‌گیرد، مهاجرت را اجرا
   می‌کند، سلامت را می‌سنجد و اگر ناموفق بود خودکار به نسخهٔ قبل برمی‌گردد.
5. `bash hub/deploy/switch-from-landing.sh` در بلوک pisheyar.com فایل `/opt/edge/Caddyfile` مقصد را از `oly-web:80` به `oly-hub:80`
   تغییر می‌دهد (ابتدا پشتیبان، سپس `caddy validate` و `caddy reload` ملایم) و صفحهٔ موقت را برمی‌دارد. اگر چیزی خراب شود فایل قبلی برمی‌گردد.
6. پشتیبان روزانه: `0 4 * * * /opt/oly/backup.sh`. بازیابی: `/opt/oly/restore.sh <زمان>`.
7. نخستین مدیر: ابتدا ثبت‌نام کنید، سپس نقش را با دستور artisan (بخش انگلیسی، گام ۷) به admin تغییر دهید؛ ورود به `/admin` تأیید دومرحله‌ای (TOTP) را راه می‌اندازد.

نکتهٔ امنیتی: Laravel فقط از Caddy (زیرشبکهٔ داکر در `HUB_TRUSTED_PROXIES`) و از Cloudflare (محدودهٔ رسمی IP) سرایند نشانی کاربر را می‌پذیرد.
حریم خصوصی: بدون درخواست به سرویس بیرونی، بدون ردیاب؛ هر کاربر می‌تواند داده‌هایش را بگیرد یا حسابش را حذف کند.

## Analytics consent

Public site pages (`layouts/site`) carry a consent banner (`#consent`, texts in `lang/*/hub.php` under `consent`) and `public/assets/consent.js`. Google Analytics (GA4, `GA_MEASUREMENT_ID`, default `G-RXXJDHL8EL`) uses Consent Mode v2 basic: gtag is loaded only after "Accept"; the choice is kept in localStorage (`oly-consent`); the footer "Cookie settings" button reopens the banner and withdrawing deletes the `_ga` cookies. Admin, account, device, API and the fallback host never load it. The CSP in `ForceHttps` allows only the Google Tag Manager and Analytics hosts for script, connect and image sources.
