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

Setting `lan_access` (default off). When it was on at start, the server binds `0.0.0.0` (`PARDEH_HOST` overrides); a change
needs a restart, and turning it off blocks remote clients immediately. Requests from loopback are always allowed; any other
client must hold the `pardeh_lan` cookie (HttpOnly, SameSite=Lax). The cookie is an HMAC of the random access token, obtained
by `POST /api/lan/enter {token}` (constant-time compare, 10 failures per minute then 429). The QR code in Settings encodes
`http://<ip>:<port>/#lan=<token>`; the fragment is never sent to a server, so the token cannot reach an access log, and the
frontend posts it once and strips it. `POST /api/lan/rotate` makes a new token and signs every phone out. `/api/lan*`
management is loopback-only. Host headers must be an IP or this machine's name (DNS-rebinding protection); state-changing
requests need a same-origin `Origin`. The static app shell is public (it contains no data).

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
