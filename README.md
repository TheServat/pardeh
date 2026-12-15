<p align="center"><img src="brand/mark.svg" alt="Pisheyar" width="96" height="96"></p>

<h1 align="center">Pisheyar</h1>

<p align="center"><strong>Learn anything from videos, with dual subtitles.</strong><br>
A private video library and player that downloads, transcribes, translates and teaches on your own computer, plus a community,
learning roadmaps and an Android app. Languages, programming, science, anything you can learn from a video.</p>

<p align="center">
  <a href="https://pisheyar.com"><b>pisheyar.com</b></a> ·
  <a href="https://pisheyar.com/en/">English site</a> ·
  <a href="https://pisheyar.com/en/download">Download</a> ·
  <a href="https://pisheyar.com/en/learn">Learn</a> ·
  <a href="https://pisheyar.com/en/community">Community</a> ·
  <a href="#setup-from-source">Run from source</a> ·
  <a href="docs/packaging.md">Build installers</a>
</p>

<p align="center">
  <a href="https://github.com/TheServat/pardeh/actions/workflows/ci.yml"><img src="https://github.com/TheServat/pardeh/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/TheServat/pardeh/releases"><img src="https://img.shields.io/github/v/release/TheServat/pardeh?include_prereleases&label=release&color=f59a4e" alt="Release"></a>
  <a href="https://pisheyar.com"><img src="https://img.shields.io/badge/website-pisheyar.com-e0503f" alt="Website: pisheyar.com"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Android-2b2130" alt="Windows, macOS, Linux, Android">
</p>

<p align="center"><a href="https://pisheyar.com"><img src="brand/cover.png" alt="Pisheyar: your videos, with bilingual subtitles" width="880"></a></p>

<div dir="rtl">

**پیشه‌یار** برای یادگیری هر موضوعی از ویدیوست: زبان، برنامه‌نویسی، علوم و هر چیز دیگر. لینک یوتیوب را بدهید تا ویدیو دانلود شود،
زیرنویس (در صورت نبودن، با تشخیص گفتار روی همین دستگاه) ساخته شود و به فارسی ترجمه شود. زیرنویس فارسی و انگلیسی هم‌زمان نمایش
داده می‌شوند، با کلیک روی هر واژه معنی آن را می‌بینید و واژگان را با فلش‌کارت مرور می‌کنید. کتابخانه و واژه‌های شما روی کامپیوتر
خودتان می‌ماند. در وب‌سایت می‌توانید زیرنویس به اشتراک بگذارید، مسیرهای یادگیری را دنبال کنید و در جدول برترین‌ها بالا بروید.
برنامهٔ اندروید هم دارد.

وب‌سایت: [pisheyar.com](https://pisheyar.com) · دانلود: [صفحهٔ دانلود](https://pisheyar.com/download) · [صفحهٔ نسخه‌ها](https://github.com/TheServat/pardeh/releases)

</div>

| Library | Watch with dual subtitles |
|---|---|
| ![Library](brand/screenshots/library.webp) | ![Watch page with Persian and English subtitles and the transcript](brand/screenshots/watch.webp) |
| **Vocabulary and flashcards** | **Settings** |
| ![Vocabulary](brand/screenshots/vocabulary.webp) | ![Settings](brand/screenshots/settings.webp) |

## What Pisheyar is

| Part | What it does |
|---|---|
| **Desktop app** (Windows, macOS, Linux) | A local video library and player. Paste a YouTube link (video or playlist) and Pisheyar downloads it with yt-dlp, fetches subtitles, **generates them with a local speech model when none exist**, and translates to Persian. Persian (RTL) and English subtitles show at once; tap a word for its meaning, save it, review with flashcards. Speaking practice, MCP agents, categories, tags, playlists, several library folders, and watching on your phone over the local network (QR token). |
| **Community** (pisheyar.com/community) | Share your subtitles and summaries, like, comment, save, and follow contributors. A leaderboard (Solar Hijri months, Tehran time) shows who contributes the most. |
| **Learn** (pisheyar.com/learn) | Step-by-step roadmaps for any subject built from videos with dual subtitles: official ones and roadmaps made by the community, with categories, search and per-lesson notes. |
| **Android app** (`mobile/`) | Your library on the phone with dual subtitles and tap-a-word, the community feed and Learn roadmaps. APK files are on the [download page](https://pisheyar.com/en/download) (arm64 by default; armeabi-v7a and x86_64 when the release has them). |
| **Hub and website** (`hub/`) | The Laravel server behind pisheyar.com: the bilingual site (fa and en), community, Learn, leaderboard, sync between your devices, release mirror and admin panel. **Sign in with Google, Telegram, Bale or email**; the desktop app works without any account. |

**Privacy: local-first.** Videos, subtitles, vocabulary and history stay on your computer. Nothing reaches the Hub unless you sign in and
choose to sync or share, and a video marked private is never published. Subtitle text leaves the machine only if you pick an online
translation service. Analytics on the public site run only after you accept the cookie banner.

* Backend: Python 3.12, FastAPI, SQLite (plain SQL), faster-whisper, tinyasr (via a small Rust helper), yt-dlp
* Frontend: Vue 3 + Vite + TypeScript, Persian-first RTL UI (Vazirmatn bundled), English switch
* Desktop: Tauri 2 shell around the same backend and frontend, installers for Windows, macOS and Linux
* Mobile: Flutter (Android first). Hub: Laravel (PHP), Docker
* The desktop app listens on `127.0.0.1` by default (optional, token-protected LAN access). The API is plain HTTP/JSON + SSE.

## Features

| Area | What you get |
|---|---|
| Library | Categories, tags, playlists (YouTube playlists recreated), continue watching, watched markers, filters kept in the URL (unwatched, in progress, watched, under 20 min, Persian subtitles, comprehension), Ctrl+K command palette, search across every subtitle |
| Download | YouTube video or playlist via yt-dlp, channel/playlist subscriptions with a background checker, cookie helper for the bot check |
| Subtitles | Manual or auto YouTube captions rebuilt into sentence-aligned cues from word timing; local speech to text (tinyasr for Persian, Whisper for English) when no English exists; Persian translation (Google, Ollama, OpenRouter, Gemini, or the built-in offline model) |
| Local models | A model manager in Settings: download only what you want, none in the installer. **tinyasr en-fa** (35 MB) is the default for Persian: fast, accurate, runs on weak computers, exact word times. Whisper large-v3-turbo / small for English and other languages, **Nava** as an optional higher-accuracy Persian model for strong machines, **TranslateGemma 4B** for offline English and Persian translation. Resumable, SHA256-verified downloads from pinned revisions, recommendations from your RAM and CPU; CPU-only is enough ([docs/models.md](docs/models.md)) |
| Player | Playlist autoplay with a 5 s cancelable countdown, Persian (RTL) and English at once, bilingual transcript, sync offset, cue editor, bookmarks, chapters, seek-bar previews, cinema glow, mini player, audio-only mode with sleep timer |
| Learning | Click a word for its meaning, vocabulary with spaced-repetition flashcards, word colours (new / learning / known), comprehension score per video, sentence repeat, auto-pause, blurred Persian until you ask, Anki export with audio and image |
| AI | Summary article with clickable timestamps, generated chapters, per-task model picker with prices and recommendations |
| Stats | `/stats`: watch time per day (30 days), words saved and reviewed, review streak, known words, top channels |
| Export | Anki deck (.apkg), MP3 of a video, summary as Markdown, subtitles as SRT or VTT (optionally with your sync offset), MKV with Persian + English soft subtitles (stream copy) |
| Pronunciation | Speaker buttons on words and lines, with the voices of your operating system (voice, speed, American or British), shortcut **S** ([docs/pronunciation.md](docs/pronunciation.md)) |
| Updates | Signed in-app updates in the desktop app: quiet checks, background download, you choose when to restart ([docs/updates.md](docs/updates.md)) |
| Phone | Android app (library, dual subtitles, community, Learn), or optional LAN access with a QR token and an installable PWA |
| Community and Learn | Share subtitles, likes, comments, follows, leaderboard, roadmaps; sign in with Google, Telegram, Bale or email ([docs/hub.md](docs/hub.md)) |

## Project layout

| Folder | What it is |
|---|---|
| `backend/` | The engine: FastAPI app, job queue, yt-dlp, speech-to-text, translation, learning features (Python) |
| `frontend/` | The app UI (Vue 3, TypeScript), also served as an installable PWA |
| `desktop/` | Tauri 2 desktop shell, installers and tray (Rust) |
| `extension/` | Browser extension that hands YouTube cookies to Pisheyar for the bot check |
| `hub/` | The Laravel Hub: pisheyar.com website (fa and en), community, Learn, leaderboard, sign-in, sync, release mirror, admin |
| `mobile/` | The Android app (Flutter) |
| `landing/` | Retired static landing page; pisheyar.com is now served by `hub/` |
| `brand/` | Logo, icons, cover and screenshots (`scripts/render_brand.sh` renders them) |
| `docs/` | Packaging, updates, pronunciation and other notes |

## Install

Download the installer for your system from the [Releases page](https://github.com/TheServat/pardeh/releases) and check it
against `SHA256SUMS` if you like. The installers include everything (ffmpeg, the downloader, the speech engine code and the 1 MB tinyasr helper); speech
and translation models are downloaded on first use into your data folder. The default Persian model is 32 MB; the
Whisper and translation models are 0.5 to 2.5 GB each.

| System | File | Notes |
|---|---|---|
| Windows 10/11 | `Pisheyar_<version>_windows-x64-setup.exe` (or `.msi`) | Installs for the current user, no administrator rights needed |
| macOS, Apple silicon | `Pisheyar_<version>_macos-arm64.dmg` | Drag Pisheyar to Applications |
| macOS, Intel | `Pisheyar_<version>_macos-x64.dmg` | Drag Pisheyar to Applications |
| Linux | `Pisheyar_<version>_linux-x64.AppImage` or `.deb` | Ubuntu 22.04 or newer and similar |

* **Windows SmartScreen:** releases that are not code signed show "Windows protected your PC". Click *More info*, then
  *Run anyway*.
* **macOS first run (unsigned builds):** open the `.dmg`, drag Pisheyar to Applications, then right-click the app, choose
  *Open*, and confirm. If macOS says the app is damaged, run `xattr -dr com.apple.quarantine /Applications/Pisheyar.app` once.
* **Linux AppImage:** make it executable and run it: `chmod +x Pisheyar_*.AppImage && ./Pisheyar_*.AppImage`. For the `.deb`:
  `sudo apt install ./Pisheyar_*.deb`.

Pisheyar keeps its library, database and downloaded models in the system application-data folder (`%APPDATA%\Oly`,
`~/Library/Application Support/Oly`, `~/.local/share/Oly`). Set `OLY_DATA` (or `PARDEH_DATA`) to use another folder. A data folder from the earlier name "Pardeh" is copied once on first start and left in place. Logs are in the system log folder (the start-up error screen has an "Open logs" button). Closing the window keeps Oly running in the tray
so downloads continue; use the tray icon's *Quit* to exit. The desktop app listens on this computer only until you turn on
local network access in Settings to watch on your phone.

**Android:** download the APK from the [download page](https://pisheyar.com/en/download) (arm64 for most phones) and allow installing from
that source when the phone asks. Building installers and APKs yourself and publishing releases: [docs/packaging.md](docs/packaging.md);
Android build notes are in `docs/mobile.md`. Releases are mirrored by the Hub, which verifies each file against `SHA256SUMS`.

## Setup (from source)

Requirements: [uv](https://docs.astral.sh/uv/) (`pip install uv`), Node 20+, ffmpeg on PATH.

```powershell
cd backend
uv sync                 # creates .venv with Python 3.12; installs yt-dlp, faster-whisper, deno, PO-token plugin
# optional, NVIDIA GPU: CUDA libraries for faster-whisper (~1 GB)
uv sync --extra cuda
cd ../frontend
npm install
```

Run (backend with reload on :8765 + Vite on :5173, open http://127.0.0.1:5173):

```powershell
python scripts/dev.py
python scripts/dev.py --prod     # build the frontend and serve everything from http://127.0.0.1:8765
```

Tests: `cd backend && .venv\Scripts\python -m pytest` and `cd frontend && npm test && npm run build`.
Tests never touch YouTube, Ollama or paid APIs (everything is mocked).

### YouTube specifics

* yt-dlp needs a JavaScript runtime: `uv sync` installs the `deno` PyPI package into the venv, and Pisheyar puts the venv
  `Scripts` folder on PATH for yt-dlp. Settings shows whether deno is found.
* `bgutil-ytdlp-pot-provider` (PO-token plugin) is installed. For the strongest results also run its token server
  (Docker: `docker run --name bgutil -p 4416:4416 -d brainicism/bgutil-ytdlp-pot-provider`).
* "Sign in to confirm you're not a bot": give Pisheyar cookies from a **secondary Google account**:
  Settings -> YouTube cookies (upload/paste `cookies.txt`, or use the companion extension in `extension/`).
  Cookies are stored in `data/cookies.txt`, never logged and never returned by the API.
* YouTube changes often: Settings -> "Update downloader" upgrades yt-dlp and the plugin without restarting.

## Models (not downloaded during development)

Models are not bundled and not downloaded behind your back. Open **Settings > Local models** and install the ones you want.
Details, the evaluation, sizes and licences are in [docs/models.md](docs/models.md). Choose model, device and compute type in Settings.

| Model | Best for | Download | RAM | Measured on this project's test machine (CPU) |
|---|---|---|---|---|
| **tinyasr en-fa** (default for Persian) | Persian speech, weak or old computers, long audio | 32 MB (35 MB on disk) | about 140 MB | Persian FLEURS 7.3 % word / 2.3 % character error, real-time factor 0.017 (1 hour of audio in about 1 minute); English 9.9 % |
| Whisper large-v3-turbo (default for English) | English and other languages | 1.6 GB | about 2 GB | more accurate than tinyasr on English |
| Whisper small | other languages on weak machines | 0.5 GB | about 1 GB | English 5.7 %, Persian 55 % (do not use it for Persian) |
| Nava (optional) | conversational Persian on strong machines | 1.6 GB | about 2 GB | model card: FLEURS fa 8.7 %; could not be run on the test machine (memory) |

`stt_model = "auto"` (default) uses tinyasr for Persian, Whisper for English (tinyasr instead on a machine with under 6 GB of RAM or
without AVX2, or when no Whisper is installed) and lets tinyasr pick Persian or English per sentence when the language is unknown.
**Hardware:** any 64-bit CPU (Windows, macOS Intel or Apple silicon, Linux x86-64); 4 GB of RAM is enough for tinyasr, 8 GB for the Whisper
turbo model, and a strong machine for Nava (it did not fit in memory on the test machine). A GPU is not needed. The numbers are read speech in a small sample; see the caveats in [docs/models.md](docs/models.md).

```powershell
# Optional: translation through Ollama instead of the built-in model
ollama pull translategemma
```

Subtitle policy: manual YouTube subtitles first; otherwise YouTube's auto-captions (`en-orig`) cleaned into proper cues;
a local speech model only when no English exists (and per video on request). YouTube's machine-translated Persian is kept as a separate
track; Pisheyar's own translation is preferred, switchable in the player's CC menu.

## Translation providers (Settings)

| Provider | Notes |
|---|---|
| Built-in model (offline) | TranslateGemma 4B run by a bundled llama.cpp server; install the model in Settings > Local models |
| Ollama (local) | `ollama pull translategemma`; set URL/model in Settings |
| Google Translate | free, **unofficial and rate limited** web endpoint |
| OpenRouter | API key, model id e.g. `google/gemma-3-27b-it:free` |
| Gemini | API key (sent in a header, never in URLs/logs) |

API keys live in `data/secrets.json` (git-ignored) and are masked in the UI.
Translation works in batches with surrounding context, validates the cue count (splits the batch on mismatch), retries
with backoff and resumes from a checkpoint after a restart.

### Translation modes and quality

Settings > Subtitle translation: `google` (free, always normalised to Persian typography: half spaces, ، ؛ ؟ «», ی/ک), `google+llm-fix` (Google draft, an LLM rewrites only the flagged sentences, about 0.001 USD per 30 min), `llm` (glossary + context + structured output, about 0.008 USD per 30 min with `anthropic/claude-haiku-5.5` on OpenRouter, recommended) and `local` (Ollama). Each video has an editable glossary in the watch page, and the job message and track details show tokens and estimated cost. Compare modes with `python scripts/eval_translation.py` (dry run; `--live` for real calls). Details: [docs/translation.md](docs/translation.md).

## Learning and viewing aids

Transcript panel, click-a-word meanings with a vocabulary deck and spaced-repetition review, sentence repeat, auto-pause, subtitle sync offsets, cue editing, bookmarks, seek-bar previews, cinema glow, mini player, continue watching and a Ctrl+K command palette. See [docs/learning.md](docs/learning.md).

## Summaries, chapters, search, subscriptions, phone access

AI summary article per video (Ollama, OpenRouter or Gemini, Persian or English, short or detailed, timestamps that seek the
player), chapters (YouTube's own or LLM-generated), full-text search across all subtitles (`/search`), channel/playlist
subscriptions with a background checker (`/subscriptions`), a per-task model picker with prices and recommendations in
Settings, and optional access from a phone on the local network with a QR token and an installable PWA. Details, endpoints
and safety notes: [docs/discover.md](docs/discover.md).

## Agents (MCP)

Pisheyar has a built-in [Model Context Protocol](https://modelcontextprotocol.io) server so assistants such as Claude, Cursor
or Claude Code can search your library, run jobs and translate with their own model. Off by default, loopback only, one
token per app with scopes, confirmation for destructive actions and an activity log. Turn it on in
**Settings > Agents (MCP)**; setup per client, every tool and the security model are in [docs/mcp.md](docs/mcp.md).

## Keyboard shortcuts (player)

| Key | Action |
|---|---|
| `Space` / `K` | play / pause |
| `C` / `E` | Persian / English subtitles on or off |
| `H` (hold) / `Shift+H` | reveal blurred Persian / toggle blur |
| `R` / `A` | repeat the current line / auto-pause after each line |
| `[` / `]` | subtitles 0.1 s earlier / later |
| `B` | add a bookmark |
| `T` | cinema mode |
| `Ctrl+K` | command palette |
| `?` | all shortcuts |

## Status / not implemented

* **Parakeet TDT 0.6B v3** engine: interface and Settings entry exist, but the sherpa-onnx path is a stub
  (raises "not implemented"); faster-whisper and tinyasr are complete.
* Whisper on this machine's GPU needs the `cuda` extra; without it `auto` falls back to CPU int8.
* Pisheyar runs one engine per data folder (a lock file `engine.lock`); a second start exits with a clear message.
* Changing the download folder does not move existing files: they stay where they are and keep working (the old folder is
  best kept in the library folder list). See [docs/library-folders.md](docs/library-folders.md).

## Code layout

```
backend/pardeh/{domain,services,adapters,api}   # pure logic / use cases / yt-dlp,STT,translators,SQLite / HTTP
frontend/src                                     # Vue app (lib/ holds pure, tested logic; components/ and views/ the UI)
desktop/src-tauri                                # desktop shell (Rust): engine start-up, tray, single instance
scripts/dev.py                                   # one command dev runner
```

## شروع سریع (فارسی)

ساده‌ترین راه: نصب‌کنندهٔ سیستم خود را از [صفحهٔ دانلود](https://github.com/TheServat/pardeh/releases) بگیرید. مراحل زیر برای اجرا از سورس است.

1. نصب: `pip install uv` سپس در پوشهٔ `backend` دستور `uv sync` و در پوشهٔ `frontend` دستور `npm install`.
2. اجرا: `python scripts/dev.py` و باز کردن `http://127.0.0.1:5173`.
3. افزودن ویدیو: روی «افزودن ویدیو» بزنید و نشانی ویدیو یا فهرست پخش یوتیوب را بچسبانید.
4. اگر یوتیوب «ربات نیستم» خواست: تنظیمات ← «کوکی‌های یوتیوب» (با یک حساب گوگل دوم).
5. زیرنویس: اگر انگلیسی نبود خودکار ساخته می‌شود؛ با «ترجمه به فارسی» ترجمه کنید. مدل‌ها در تنظیمات قابل انتخاب‌اند
   (برای Ollama: `ollama pull translategemma`).
6. در پخش‌کننده کلید `?` میان‌برها را نشان می‌دهد؛ `C` و `E` زیرنویس فارسی و انگلیسی را روشن/خاموش می‌کنند.
7. یادگیری زبان: روی هر کلمهٔ انگلیسی بزنید تا معنی‌اش بیاید و در «واژه‌ها» ذخیره شود؛ مرور با فلش‌کارت و خروجی Anki.
8. خلاصهٔ مقاله‌ای، فصل‌ها و جست‌وجو در گفتار همهٔ ویدیوها در صفحهٔ تماشا و منوی بالا هستند. مدل هر کار را در تنظیمات انتخاب کنید.

## Pisheyar mobile (Android)

`mobile/` is a Flutter app for the phone: sign in with your Pisheyar account, see the YouTube videos you subtitled on the desktop,
and play them in the official YouTube player with your English and Persian subtitles on top (tap a word for its translation;
the position syncs back to the desktop). Build with `cd mobile && flutter build apk --debug`. See [docs/mobile.md](docs/mobile.md).

## Pisheyar Hub (community server and website)

`hub/` is the Laravel server behind **pisheyar.com** (it replaced the old static landing page in `landing/`): shared subtitles with forks
and votes, comments, likes, follows and the leaderboard, Learn roadmaps (official and community), search, playlists, private sync
between your devices, the release mirror, and the bilingual website with an admin panel. Sign-in methods: email, Google, Telegram
(OpenID Connect) and Bale (bot flow). Public pages are cacheable and cookie-free, with a strict CSP, and Google Analytics loads
only after consent. Develop with Docker only (`hub/run.sh vendor/bin/phpunit`);
deploy to the shared server with `hub/deploy/deploy.sh`. Everything about it (deployment, Cloudflare, storage format, search,
sync protocol, privacy) is in [docs/hub.md](docs/hub.md).

The desktop app connects to it from **Settings, Pisheyar account**: sign in through the browser (device flow, Google works too), and
your subtitles, vocabulary, progress and settings follow you to your other devices and to the phone app. Your own subtitles are
synced privately to your account (also for videos marked private); only the "share my subtitles" switch publishes them, and
never for a video marked private. The client side (what is sent, how conflicts resolve, the security rules, the development
override `OLY_HUB_URL`) is in the "Desktop client" section of [docs/hub.md](docs/hub.md#desktop-client).

## Brand

`brand/mark.svg` is the Pisheyar mark (the "O" drawn as a speech bubble around a play symbol; readable down to 16 px),
`brand/mark-mono.svg` its single-colour variant, `brand/cover.html` the cover image and `brand/screenshots/` the app
screenshots (taken from original demo content). `bash scripts/render_brand.sh` renders both with headless Edge/Chrome and installs
the favicon and PWA icons in `frontend/public`; bump `CACHE` in `frontend/public/sw.js` when an icon changes.

## License

The Pisheyar desktop application (`backend/`, `frontend/`, `desktop/`, `packaging/`, `scripts/`, `landing/`, `extension/`) is free
software under the **GNU General Public License, version 3 or (at your option) any later version** (GPL-3.0-or-later).
Copyright (c) 2026 Sajjad Servatjoo. See [LICENSE](LICENSE). The complete corresponding source of every release is in this
public repository, <https://github.com/TheServat/pardeh> (tag per release); that is also the written source offer GPL
section 6 requires. Licences of bundled third-party software are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which is
generated at build time and shipped with every installer and in Settings > About > Licences.

**The Hub (`hub/`) is not covered by the GPL.** It is a separate, proprietary network service (see [hub/LICENSE](hub/LICENSE),
all rights reserved). The desktop app only talks to it over HTTP and contains no Hub code. Download only content you have the
right to download.
