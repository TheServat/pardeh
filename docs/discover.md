# Summaries, chapters, search, subscriptions, LAN access and models

All of these live behind `/api` and share the job queue, the settings file and migration 3.

## Summary article (per video)

* `POST /api/videos/{id}/summary {lang: fa|en, length: short|detailed, provider?, force?}` answers `{cached, job}`.
  `GET .../summary?lang&length` returns the stored article plus `stale` (the transcript changed since it was made);
  `GET .../summary.md` downloads Markdown with `[mm:ss]` citations turned into `youtu.be/ID?t=` links.
* Pipeline (`services/summaries.py`): the transcript (English track first, else Persian) is cut into time-marked chunks that
  fit the provider's context (`domain/transcript.py`; Ollama uses `ollama_num_ctx` clamped to 4k-16k). Each chunk becomes
  notes (map); notes are condensed again if they still do not fit (bounded rounds); one final request writes the article
  (title, TL;DR, sections, key takeaways, `[mm:ss]` citations). Citations beyond the video length are removed.
* Idempotent: job dedupe key `summary:<video>:<lang>:<length>`; the article is cached by transcript hash (a repeat
  request is `cached: true` without any LLM call); chunk notes are cached in `tcache` by content, so a retry or restart
  resumes without repeating finished calls. Cancel works between and inside calls.
* Failures carry a code in the job message (`llm_missing_key`, `llm_unreachable`, `llm_timeout`, `llm_model_missing`,
  `llm_rate_limited`, `llm_bad_response`, `llm_error`, `no_transcript`); the UI shows a Persian toast per code. A missing
  key or transcript is rejected at submit time. Provider calls (`adapters/llm.py`) have timeouts, bounded retries with
  jittered backoff and never log keys.

## Chapters

`GET /api/videos/{id}/chapters` returns `{source: youtube|llm|null, chapters: [{start, title}]}`. YouTube chapters are
stored from the yt-dlp probe during download and are never overwritten by generated ones (unless `force`).
`POST .../chapters/generate` runs an LLM job over the transcript (JSON per chunk, then sorted, deduplicated and clamped).

## Subtitle search

`GET /api/search?q&lang` queries an FTS5 index (`cues` + `cue_fts`, external content). The index is written inside the
same transaction as `Library.save_subtitle` / `delete_subtitle`, and rows disappear with the video (cascade). Text is
normalised 1:1 (Arabic letter forms, digits, ZWNJ) so Persian variants match and highlight offsets stay valid. Queries
are tokenised and quoted, so user text cannot inject FTS syntax. Existing libraries are indexed by a single-flight
background backfill at startup (and whenever unindexed tracks are detected); `POST /api/search/reindex` runs it on demand.
Results are grouped per video; opening a hit goes to `/watch/:id?t=SECONDS`.

## Subscriptions

`POST /api/subscriptions {url, max_height?, auto_subs, translate, backfill}` follows a channel (`/@name`, `/channel/..`)
or playlist. The first check downloads the newest `backfill` videos and only marks older ones as seen; later checks
enqueue what is new (at most 25 per check). A scheduler thread (jittered, one tick per minute) enqueues a `subcheck` job
for every due subscription; the job dedupe key makes this single-flight. The interval is the setting
`subscription_check_hours` (default 6). Failures are recorded on the subscription (`last_error`, `fail_count`) and back
off exponentially from 15 minutes up to 24 hours; a bot check / cookies error also pauses every subscription for 6 hours.
The queue never retries a check job, so there are no retry storms. `last_checked_at` is the last successful check.
Per-subscription `max_height`, `auto_subs` and `translate` are carried in the download job payload.

## Local network (phone) access

Settings `lan_access` (default off) and `lan_port` (default 47865). When `lan_access` was on at start, the engine opens a
**second listener** on `0.0.0.0` with the stable `lan_port`, next to its private loopback listener (random port in the desktop
app). The stable port keeps the phone's address and the QR code the same between launches. If that port is taken or reserved
by Windows (Hyper-V/WSL excluded ranges, WinError 10013), `netbind.py` tries the next four ports and then OS-chosen ones
(bounded); the socket is bound and held by the engine, so nobody can take it afterwards. `GET /api/lan` reports the actual
`port`, the `preferred_port`, `port_changed`, `bind_error` (`port_unavailable`/`bind_failed` when no port could be opened;
Pisheyar keeps working on this PC) and the QR link always uses the actual port. A change needs a restart, and turning
`lan_access` off blocks remote clients immediately. The loopback listener never changes: it binds exactly the port it was
given (`OLY_PORT`) and exits with code 74 when it cannot, so the desktop shell picks another port. `PARDEH_HOST` set to a
non-loopback address keeps the old single-listener behaviour. Requests from loopback are always allowed; any other
client must hold the `pardeh_lan` cookie (HttpOnly, SameSite=Lax). The cookie is an HMAC of the random access token, obtained
by `POST /api/lan/enter {token}` (constant-time compare, 10 failures per minute then 429). The QR code in Settings encodes
`http://<ip>:<port>/#lan=<token>`; the fragment is never sent to a server, so the token cannot reach an access log, and the
frontend posts it once and strips it. `POST /api/lan/rotate` makes a new token and signs every phone out. `/api/lan*`
management is loopback-only. Host headers must be an IP or this machine's name (DNS-rebinding protection); state-changing
requests need a same-origin `Origin`. The static app shell is public (it contains no data).

**Phone connected.** A phone that passes `/api/lan/enter` (or later sends its session cookie) is remembered in memory (address
and time only); `GET /api/lan` returns it as `phone` and Settings shows "Phone connected" (polled every 3 s), so the user
sees that the QR scan worked.

### Firewall (desktop app)

A phone can only connect if the computer's firewall lets it. The desktop shell (`desktop/src-tauri/src/firewall/`) checks
this when LAN access is on, when the Settings card opens or the window regains focus, and shows the result in Settings plus a
dismissible banner:

* **Windows.** Reads `INetFwPolicy2` through COM (no PowerShell): is the firewall on for an active profile, is the active
  network Public, is there an enabled inbound allow rule covering `pardeh-backend.exe` or the port on an active profile, and
  does a block rule for the program exist (what Cancel on the Windows prompt creates; block rules win over allow rules).
  The button *Allow Pisheyar on my network* starts an elevated copy of the app (`--firewall-fix`, one UAC prompt, no shell
  quoting) that removes Pisheyar's own block rules and (re)creates a single rule *Pisheyar (local network)*: program = the engine, TCP,
  the LAN port, remote addresses `LocalSubnet`, profiles Private and Domain. It is idempotent (the rule is replaced, never
  duplicated), refuses any program other than `pardeh-backend.exe` and ports below 1024, and only one fix runs at a time;
  a check answer that was overtaken by a newer check or a fix is dropped. Public networks are never allowed silently: the UI
  explains the situation, opens Windows network settings to switch the network to Private, and offers an explicit, warned
  *Allow on public networks too*. If UAC is declined or the change fails, the UI shows the exact manual steps (a `netsh`
  command and the Windows Security path). The result is re-checked after every fix.
* **macOS / Linux.** Best effort: the application firewall state (`socketfilterfw --getglobalstate`), ufw (`ENABLED=yes` in
  `/etc/ufw/ufw.conf`) or firewalld (`/run/firewalld`) is detected cheaply, and guidance text with the port is shown. There
  is no automatic fix.

The other listeners never involve the firewall: llama-server binds `127.0.0.1` with a random port and API key (3 attempts
with a fresh port), the speech recogniser runs over stdio, and MCP is served on the engine's loopback listener only.

PWA: `manifest.json`, icons and `sw.js` make the app installable. The service worker caches only the app shell, never
`/api`, media or range requests. Service workers need a secure context (localhost or HTTPS), so over plain `http://<lan-ip>`
the phone uses the app as a normal page ("add to home screen" still works as a shortcut); put HTTPS in front for full install.

## Models per task

`Settings.task_models` stores `{provider, model}` per task: `translate`, `polish`, `summary`, `chapters`, `lookup`.
Tasks without an entry derive theirs from the old single-model settings (`translation_provider`, `openrouter_model`,
`gemini_model`, `ollama_model`, `polish_provider`, `summary_*`), so existing settings keep working;
`SettingsStore.model_for(task)` is the one getter other modules use.

`GET /api/models?provider=openrouter|gemini|ollama&task=...` (`services/model_catalog.py`):

* OpenRouter: the public catalogue, text-output models only, prices per 1M tokens; 10 s timeout, cached 6 h in memory and in
  `data/models_openrouter.json`; on failure the stale copy, else a built-in fallback list (`source` says which).
* Ollama: `/api/tags` of the configured URL (3 s timeout). Gemini: the models endpoint when a key exists, else a static list.
* Each model has `cost_30min`, the estimate for a 30-minute video (7k input tokens; output 14k translate/polish, 3k summary,
  1k chapters). `recommendation` names the first recommended id present in the live list and lists the unavailable ones.
  The recommendations and their reasons are one constant, `RECOMMENDED` in `model_catalog.py`; revise them there.
