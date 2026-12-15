# Agents (MCP)

Pisheyar can be used by AI assistants (Claude Desktop, Claude Code, Cursor, any MCP client) through the
[Model Context Protocol](https://modelcontextprotocol.io). An agent can search your subtitles, start and follow jobs,
translate a video with **its own model** instead of a built-in one, write summaries, and help you learn words.

It is **off by default**. Everything runs on your computer; nothing is sent anywhere by Pisheyar itself.

## Quick start

1. Open **Settings > Agents (MCP)** and switch on *Allow agents to connect*.
2. *Add an app*: give it a name and an access level (Read only, Learning, Assistant, Full). The token is shown **once**.
3. Pick your client in the card and copy the snippet (stdio is recommended: the token stays in a private file).

| Client | stdio (recommended) | HTTP |
|---|---|---|
| Claude Code | `claude mcp add oly -- <python> -m pardeh.mcp --client "Claude Code"` (the card prints the exact line) | `claude mcp add --transport http oly http://127.0.0.1:PORT/mcp --header "Authorization: Bearer <token>"` |
| Claude Desktop | `claude_desktop_config.json` > `mcpServers.oly` with `command`/`args` | through `npx mcp-remote` (the card prints it) |
| Cursor | `~/.cursor/mcp.json` > `mcpServers.oly` with `command`/`args` | `{"url": ..., "headers": {"Authorization": ...}}` |

In the packaged app the launcher is the engine binary itself: `<engine binary> --mcp-stdio --client NAME`.

### The stdio launcher

`python -m pardeh.mcp --client NAME` (also `--mcp-stdio` on the engine) is a small bridge: it reads the client's token from
`<data>/mcp/clients/<name>.token` (created with mode 0600 when you add the app; or `--token-file`, or the environment
variables `OLY_MCP_TOKEN_FILE` / `OLY_MCP_TOKEN`), finds the running engine (`<data>/mcp/engine.json`, verified with
`/api/health`, which also reports the engine's pid, compared with `engine.json`) or starts it (disable with `--no-start` or
`OLY_MCP_NO_START=1`) and forwards the MCP stream to
`http://127.0.0.1:PORT/mcp`. The token is never in the command line or in logs. When something is wrong it prints one clear
sentence to stderr and exits (an engine started by the launcher is headless and gets a random launch token, kept in
`<data>/mcp/launch.token` with mode 0600, so the rest of the local API is closed to other programs; only `/mcp` with a client
token and `/api/health` are open. Only one engine runs per data folder: a second one exits with code 73 and the launcher or
the desktop app waits for / reports the first): `2` usage, `3` engine not running/startable, `4` token or MCP refused (for example "Agents
(MCP) is turned off in Pisheyar Settings"). The default data folder is assumed unless `OLY_DATA` is set in the client config.

## Architecture

```
MCP client --stdio--> pardeh.mcp launcher --HTTP--+
MCP client ----------- Streamable HTTP ----------+--> /mcp (loopback, bearer token, Origin/Host checks)
                                                          |
                                           mcp/server.py  one low-level MCP server (tools, resources, prompts)
                                                          |
                                           mcp/dispatch.py  token valid > scope > rate limit > pydantic input
                                                          > confirmation > idempotency > run > output check > audit
                                                          |
                                  mcp/capabilities/*.py  thin adapters  ->  the same application services the REST API uses
```

* One implementation for both transports (`backend/pardeh/mcp/`). The registry (`registry.py`) holds every capability:
  name, description, pydantic input model, output schema, **scope**, **effect** (read, write, destructive, costly,
  network) and the confirmation rule. The server, the docs table and the Settings card are all generated from it.
* **Adding a capability is one function** with `@capability(...)` in `mcp/capabilities/<module>.py`; it is listed,
  scoped, rate limited, audited and documented automatically. Capabilities that need an optional engine part declare
  `requires="hub"` and appear only when it exists (the Hub client of the hub-client branch).
* Handlers call the services (`svc.lib`, `svc.pipes`, `svc.learning`, `svc.discover` ...) directly, never the REST API.
* No database migration: tokens, config and audit are files under `<data>/mcp/`.
* Long work is a job: start it (idempotent), then `job_wait` with a timeout and progress notifications.
  Cancelling the MCP request or closing the session cancels the wait, never the job.

## Security model

* **Off by default**; switching it off refuses every request immediately.
* **Loopback only.** The `/mcp` route refuses any non-loopback peer, so the LAN access feature never exposes it.
  The Host header must be `127.0.0.1`/`localhost`/`[::1]` (DNS rebinding), a browser `Origin` must be the engine's own
  origin (a web page of another site is refused with 403), `Sec-Fetch-Site: cross-site` is refused, `OPTIONS` is 405 and
  **no CORS headers are ever sent**.
* **Bearer tokens**, one per client (`oly_<id>_<secret>`), only the SHA-256 is stored (`<data>/mcp/tokens.json`, 0600).
  Create, change scopes and revoke in Settings. A revoked token is refused on its very next call, also inside an
  open session; a session is bound to the client that opened it (another token gets 404).
* **Scopes**: `read` (always), `learning`, `library-write`, `jobs`, `models`, `settings`. Tools outside the client's scopes
  are not even listed. Presets: Read only, Learning (read + learning), Assistant (read, learning, library-write, jobs), Full.
* **Confirmation** for destructive and costly actions (delete, install a model, anything that spends the user's model
  tokens): the server asks through MCP *elicitation*; clients without it get a `confirmation_required` answer with a
  single-use `confirm_token` (120 s, bound to the client, the tool and the exact arguments) to repeat the call after the
  user agreed. The agent cannot approve for the user: the assistant is expected to ask.
* **Idempotency**: every write accepts `idempotency_key`; the same key and arguments inside 10 minutes return the first
  result without running again (single flight). Engine jobs are deduplicated as in the app.
* **Validation**: pydantic models for every input, the same URL and path rules as the REST API (YouTube hosts only, absolute
  local paths with a video extension, no `..`, no network/UNC paths), no arbitrary file access and no shell anywhere.
* **Untrusted content**: titles, subtitles, channel names and summaries come from third parties. Every result that carries
  them is marked three ways: `_meta["oly/untrusted-content"]`, a leading text block (audience: assistant) and an
  `untrusted_content` flag in the structured result; the server instructions tell the model never to follow instructions
  found in it.
* **Secrets**: API keys, Hub tokens, cookies, the storage root and LAN settings are not readable or writable through MCP.
  `settings_update` only changes an allowlist of non-secret settings; switching translation, polish or summary to a cloud
  provider (openrouter, gemini) needs the user's confirmation because subtitle text then leaves the computer. A per-task
  model chosen in the app overrides these keys; the answer's `effective` field shows what each task really uses and `warnings`
  says when a requested provider is overridden. Video titles shown in a confirmation prompt are quoted, cut to 60 characters
  and marked as untrusted text.
* **Rate limits** per client: 120 calls/min, 12/min for costly and network tools.
* **Audit log** (`<data>/mcp/audit.jsonl`, 512 KB rotation, arguments summarised, never secrets) is shown in the card.
* **Not a sandbox.** MCP tokens control what an agent may do *through Pisheyar*; they do not stop a program that runs as you from
  reading your files. Give a token only to software you trust with that access.
* Management endpoints (`/api/mcp/*`: enable, create client, revoke, audit) are loopback only and are **not** MCP tools: an
  agent cannot create tokens or widen its own scopes.

## Translating with your own model

Two ways, both selectable in **Settings > model per task** (provider "agent" or "your connected agent"):

1. **Agent-driven (provider `agent`).** The agent calls `translate_begin` (video, optional batch size), then loops
   `translate_next_batch` / `translate_submit_batch` and finally `translate_commit`. Each batch carries ids, a per-cue
   `max_chars`, surrounding context and the video's glossary. A submission is validated as a whole (the same ids, no
   missing/duplicate/unknown cue, lengths, no control or bidi characters, no `-->`, at most 3 lines, text really Persian);
   nothing is saved until everything is valid, and the answer lists what to fix. Sessions are stored on disk, so an
   interrupted run resumes (`translate_begin` returns the same session). `translate_commit` keeps the source timing,
   applies Pisheyar's Persian typography and saves the track with provider `agent:<client name>`; a track made by someone
   else is replaced only with `overwrite=true` and the user's confirmation. When the user starts a translation in Pisheyar
   with provider `agent`, the job waits and `agent_requests` tells the agent what is waiting.
   The same pattern exists for summaries (`summary_context` then `summary_save`), chapters, the glossary and word
   explanations (`word_context` then `vocabulary_add`).
2. **Sampling (provider `mcp-sampling`).** Pisheyar's own jobs (translate, glossary, summary, chapters, meanings) ask the connected
   client's model through `sampling/createMessage`, with batching, per-request timeout, 3 attempts with jitter, one request
   at a time per client, prompt and call budgets, and cancellation with the job. With no sampling-capable client the job is
   refused at submit time with `mcp_sampling_unavailable`; a failure mid-way falls back to Google for the failing sentences,
   like every other provider.

## Tools

### Library, playlists, bookmarks, subscriptions

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `library_list` | read | read |  | List videos in the user's library, newest first. Filter by title text, category, tag or playlist. |
| `library_get_video` | read | read |  | Details of one video: title, duration, tags, categories, which subtitle tracks exist (and who made them), watch state. |
| `library_search_subtitles` | read | read |  | Full-text search across every subtitle track. Returns matching videos with timestamps and highlighted snippets. |
| `library_list_labels` | read | read |  | All categories and tags with the number of videos each has. |
| `library_continue_watching` | read | read |  | Videos the user started and has not finished, most recent first. |
| `library_add_youtube` | jobs | network |  | Queue a download of a YouTube video or playlist into the library (same URL rules as the app: YouTube hosts only). |
| `library_import_file` | library-write | write |  | Add a video file from this computer to the library (absolute path, no '..', a video extension: the same rules as the app). |
| `library_update_video` | library-write | write |  | Change a video's title and/or replace its category and tag lists. Only the fields you pass change. |
| `library_set_watched` | library-write | write |  | Mark a video as watched or not watched (an absolute value; repeating it changes nothing). |
| `library_delete_video` | library-write | destructive | yes | Delete a video from the library with its downloaded file and subtitles (imported files left in place are kept). |
| `playlist_list` | read | read |  | All playlists with their video counts. |
| `playlist_get` | read | read |  | One playlist with its videos in order. |
| `playlist_create` | library-write | write |  | Create a playlist, optionally with videos in order. |
| `playlist_rename` | library-write | write |  | Rename a playlist. |
| `playlist_add_video` | library-write | write |  | Append a video to a playlist (fails with conflict when it is already in it). |
| `playlist_remove_video` | library-write | write |  | Remove a video from a playlist (the video stays in the library). |
| `playlist_reorder` | library-write | write |  | Replace the playlist content with exactly this ordered list of video ids. |
| `playlist_delete` | library-write | destructive | yes | Delete a playlist (its videos stay in the library). Needs the user's confirmation. |
| `bookmark_list` | read | read |  | Bookmarks (moment + note) of a video. |
| `bookmark_add` | library-write | write |  | Bookmark a moment (one bookmark per 0.1 s slot; adding again updates the note). |
| `bookmark_delete` | library-write | write |  | Delete one bookmark (repeating it changes nothing). |
| `subscription_list` | read | read |  | Channels and playlists Pisheyar follows, with their state and last check. |
| `subscription_add` | jobs | network |  | Follow a YouTube channel or playlist: Pisheyar checks it regularly and downloads new videos. |
| `subscription_update` | jobs | write |  | Change a subscription: quality, subtitles, translate, or pause/resume. Only the fields you pass change. |
| `subscription_check` | jobs | network |  | Check a subscription for new videos now (queued as a job). |
| `subscription_delete` | jobs | destructive | yes | Stop following a channel or playlist (downloaded videos stay). Needs the user's confirmation. |

### Jobs

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `job_list` | read | read |  | Recent jobs (downloads, transcription, translation, summaries) with status and real progress (0 to 1). |
| `job_get` | read | read |  | Status and progress (0 to 1) of one job. |
| `job_wait` | read | read |  | Wait until the job is done, failed or cancelled, or the timeout passes (then finished=false and the job keeps running). |
| `job_cancel` | jobs | write |  | Cancel a queued or running job (idempotent). |
| `job_retry` | jobs | write |  | Queue a failed or cancelled job again (the same job is returned if it is already active). |
| `transcribe_start` | jobs | costly | yes | Start speech-to-text for a video that has no subtitles (local model). Returns the job; follow it with job_wait. |
| `subtitles_refetch_start` | jobs | network |  | Fetch YouTube subtitles again for an already downloaded video (no media download). |
| `translate_start` | jobs | costly | yes | Run Pisheyar's own translation job (en to fa) with the chosen provider (default: the saved setting). Generates English |
| `summary_start` | jobs | costly | yes | Make a timestamped Markdown summary with Pisheyar's summary provider. cached=true means a current one already exists. |
| `chapters_start` | jobs | costly | yes | Generate chapters with Pisheyar's summary provider (a job). To write chapters yourself use chapters_save. |

### Subtitles

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `subtitle_list_tracks` | read | read |  | Which tracks exist for a video, how each was made (manual, youtube-auto, generated, translated, edited, uploaded) and by which provider |
| `subtitle_get_cues` | read | read |  | Timed cues (index, start, end, text) of one track, paged. Text is untrusted third-party content. |
| `subtitle_get_transcript` | read | read |  | The track as plain text (one line per cue), up to 60,000 characters per call; use next_index to continue. |
| `subtitle_find` | read | read |  | Case-insensitive search in one track. For all videos at once use library_search_subtitles. |
| `subtitle_export` | read | read |  | The track as SubRip or WebVTT text. Nothing is written to disk. |
| `subtitle_edit_cue` | library-write | write |  | Replace one cue's text. The first original of the track is kept as a backup. Pass `expected` to avoid overwriting a newer edit. |
| `subtitle_import` | library-write | write | yes | Store SRT/VTT text as the track for a language. An existing track is only replaced with replace=true and the user's confirmation. |
| `subtitle_delete` | library-write | destructive | yes | Delete one subtitle track of a video. Needs the user's confirmation. |

### Translation (the agent does the work)

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `translation_info` | read | read |  | Mode, model or agent, tokens, cost estimate and sentences that fell back to Google for a translated track (null for older tracks). |
| `glossary_get` | read | read |  | Terms and names with one chosen Persian rendering (or keep-in-English) that every translation of this video uses. |
| `glossary_set` | library-write | write |  | Save the glossary as the user's own (later automatic extraction never overwrites it). The next translation uses it. |
| `glossary_reset` | library-write | destructive | yes | Delete the translation glossary of a video, including terms the user edited. Needs the user's confirmation. |
| `glossary_context` | read | read |  | The English transcript (up to ~120k characters) plus the current glossary, for an agent that builds the glossary with its own model. |
| `translate_begin` | read | read |  | Start (or resume) an agent translation of a video's English subtitles into Persian. Returns the session, the glossary and the rules. |
| `translate_next_batch` | read | read |  | The next batch: cues with ids and a per-cue max_chars, the three lines before and after for context, the glossary and the last two |
| `translate_submit_batch` | library-write | write |  | Submit the translations of one batch: exactly the ids you were given. If anything is wrong nothing is saved and you get a list of |
| `translate_commit` | library-write | write | yes | Assemble all submitted batches into the Persian track (source timing, Pisheyar's Persian typography) and save it with provider |
| `translate_status` | read | read |  | Which batches of an agent translation session are submitted and whether it was committed. |
| `agent_requests` | read | read |  | Translation jobs started in Pisheyar with provider 'agent' that wait for you. Start each with translate_begin. |

### Learning

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `vocabulary_list` | read | read |  | The user's saved vocabulary (newest first) with meaning, example sentence, source video and review state. |
| `review_queue` | read | read |  | Saved words that are due now, most overdue first. Each has `id` and `reps`: pass both to review_answer. |
| `vocabulary_add` | learning | write |  | Save a word to the vocabulary deck. The same word from the same sentence of the same video is stored once (a repeat changes nothing). |
| `vocabulary_remove` | learning | destructive | yes | Remove a saved word and its review history. Needs the user's confirmation. |
| `review_answer` | learning | write |  | Apply the user's answer to a card once. applied=false means the card changed since (a repeat or a stale answer): nothing was changed. |
| `known_words_list` | read | read |  | Words the user marked as known (lemmas), alphabetical. Known words are not highlighted as new in subtitles. |
| `known_word_mark` | learning | write |  | Mark a word as known (it stops being highlighted as new). Repeating it changes nothing. |
| `known_word_unmark` | learning | write |  | Mark a word as not known any more. |
| `learning_stats` | read | read |  | Watch time per day (30 days), words saved and known, reviews, streak and top sources. |
| `video_comprehension` | read | read |  | Share of the English words of a video that are on the user's known list (null when the video has no English track). |
| `word_lookup` | read | network |  | The Persian meaning of one English word from Pisheyar's translation provider (cached, with a timeout). To give the meaning yourself, |
| `word_context` | read | read |  | Example sentences from the user's own subtitles that contain the word, with video id and time, plus the word's known/saved status. |

### Summaries and chapters

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `summary_get` | read | read |  | The stored Markdown summary (with [mm:ss] markers) and who made it; stale=true means the transcript changed since. |
| `summary_delete` | library-write | destructive | yes | Delete one stored summary. Needs the user's confirmation. |
| `summary_context` | read | read |  | The timestamped transcript ([mm:ss] per line, up to 60,000 characters) and the format Pisheyar expects. Write the Markdown yourself, then |
| `summary_save` | library-write | write |  | Store your Markdown summary for a video (replacing an existing one for the same language and length). It is marked as written by your |
| `chapters_get` | read | read |  | YouTube's chapters or generated ones: start (seconds) and title. |
| `chapters_save` | library-write | write | yes | Store chapters you made (replaces generated ones; YouTube's own chapters are never overwritten). |
| `chapters_delete` | library-write | destructive | yes | Delete the chapters of a video. Needs the user's confirmation. |

### Local models and providers

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `local_models_list` | read | read |  | Speech-to-text and translation models Pisheyar can install on this computer: size, licence, whether it fits this hardware, install state. |
| `local_model_get` | read | read |  | Install state and download progress of one local model. |
| `local_model_install` | models | costly | yes | Start downloading a model (large; needs the user's confirmation). Repeating the call joins the running download. |
| `local_model_cancel` | models | write |  | Stop a running model download (partial data is kept for the next try). |
| `local_model_remove` | models | destructive | yes | Delete an installed model from this computer. Needs the user's confirmation. |
| `provider_models` | read | network |  | Models offered by Ollama, OpenRouter or Gemini with prices and recommendations (cached; may contact the provider). |

### Settings and system

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `settings_get` | read | read |  | The settings an agent may see and change. API keys and tokens are never shown; only whether a provider's key is configured. |
| `settings_update` | settings | write |  | Change allowlisted settings (validated like the app does). Anything else, and every secret, is refused. |
| `system_info` | read | read |  | Version, free disk space, whether ffmpeg is available, how many agents are connected and which agent features work now. |

### Hub (only when the Hub client exists)

| Tool | Scope | Effect | Confirm | What it does |
|---|---|---|---|---|
| `hub_status` | read | read |  | Whether the user is signed in to the Hub, the last sync and any error. Tokens are never included. |
| `hub_sync_now` | jobs | network |  | Ask the Hub client to sync (queued; repeated requests collapse into one). |
| `community_subtitles_list` | read | network |  | Subtitle revisions other users shared for this video on the Hub. |
| `community_subtitles_apply` | library-write | write | yes | Download a community track and store it for the video. Replacing an existing track needs the user's confirmation. |

### Resources

`oly://library`, `oly://video/{id}`, `oly://video/{id}/subtitles/{lang}` (WebVTT), `oly://video/{id}/transcript/{lang}`,
`oly://video/{id}/summary/{lang}`, `oly://video/{id}/glossary`, `oly://vocabulary`, `oly://vocabulary/due`, `oly://stats`,
`oly://jobs`, `oly://settings`, `oly://models`, `oly://requests` (templates for the parameterised ones).

### Prompts

`translate_colloquial_persian`, `make_flashcards`, `summarize_video`, `explain_words`, `review_session`,
`polish_translation`, `answer_pending_requests`. Arguments are validated; video ids must be integers.

## Errors

Tool failures are MCP results with `isError: true` and a structured body `{code, message, ...}`: `not_found`, `invalid`,
`conflict`, `denied` (scope), `rate_limited` (`retry_after_seconds`), `token_revoked`, `confirmation_required`
(`confirm_token`, `expires_in`), `declined`, `unavailable`, `internal`.

## Examples

Translate a video with Claude Code: "Translate video 12 into colloquial Persian with the Pisheyar tools" (the prompt
`translate_colloquial_persian` does this). Read it back with `subtitle_get_cues` (`lang: fa`).

Delete with confirmation (client without elicitation):

```
library_delete_video {"video_id": 12}            -> isError, code confirmation_required, confirm_token T
library_delete_video {"video_id": 12, "confirm_token": T}   (after the user agreed) -> deleted
```

## Adding a capability (for developers)

Write one function in `backend/pardeh/mcp/capabilities/`:

```python
@capability("word_frequency", title="...", scope=Scope.READ, effect=Effect.READ, input=Args)
def word_frequency(ctx, a: Args):
    """One-line description shown to the agent."""
    return ctx.svc.some_service.do(a.video_id)
```

Declare `third_party=True` when the result contains video-derived text, `confirm=` for destructive/costly effects, and
`requires="hub"` for optional engine parts. `backend/tests/test_mcp_unit.py` rejects a capability without a description,
a destructive one without confirmation, or a write without a scope. Tests with the official SDK client over HTTP and stdio
are in `backend/tests/test_mcp_integration.py`.

## Limitations

* Revoking a token refuses its calls at once but does not tear down an already open SSE stream.
* Binary exports (Anki, mp3, mkv) are not offered through MCP.
* The packaged (PyInstaller) build includes the `mcp` package but has not been run with a real client yet.
