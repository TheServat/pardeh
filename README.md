<p align="center"><img src="brand/mark.svg" alt="Oly" width="96" height="96"></p>

<h1 align="center">Oly</h1>

<p align="center"><strong>Your videos, with bilingual subtitles.</strong><br>
A private video library and player that downloads, transcribes, translates and teaches, on your own computer.</p>

<p align="center">
  <a href="https://oly.ir"><b>oly.ir</b></a> ·
  <a href="https://oly.ir/en/">English site</a> ·
  <a href="https://github.com/TheServat/pardeh/releases">Download</a> ·
  <a href="#setup-from-source">Run from source</a> ·
  <a href="docs/packaging.md">Build installers</a>
</p>

<p align="center">
  <a href="https://github.com/TheServat/pardeh/actions/workflows/ci.yml"><img src="https://github.com/TheServat/pardeh/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/TheServat/pardeh/releases"><img src="https://img.shields.io/github/v/release/TheServat/pardeh?include_prereleases&label=release&color=f59a4e" alt="Release"></a>
  <a href="https://oly.ir"><img src="https://img.shields.io/badge/website-oly.ir-e0503f" alt="Website: oly.ir"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-2b2130" alt="Windows, macOS, Linux">
</p>

<p align="center"><a href="https://oly.ir"><img src="brand/cover.png" alt="Oly: your videos, with bilingual subtitles" width="880"></a></p>

<div dir="rtl">

**Oly** کتابخانه و پخش‌کنندهٔ ویدیوی شخصی شماست: لینک یوتیوب را بدهید تا ویدیو دانلود شود، زیرنویس انگلیسی (در صورت نبودن، با
تشخیص گفتار روی همین دستگاه) ساخته شود و به فارسی ترجمه شود. زیرنویس فارسی و انگلیسی هم‌زمان نمایش داده می‌شوند، با کلیک
روی هر واژه معنی آن را می‌بینید و واژگان را با فلش‌کارت مرور می‌کنید. همه‌چیز روی کامپیوتر خودتان می‌ماند.

وب‌سایت: [oly.ir](https://oly.ir) · دانلود: [صفحهٔ نسخه‌ها](https://github.com/TheServat/pardeh/releases)

</div>

| Library | Watch with dual subtitles |
|---|---|
| ![Library](brand/screenshots/library.webp) | ![Watch page with Persian and English subtitles and the transcript](brand/screenshots/watch.webp) |
| **Vocabulary and flashcards** | **Settings** |
| ![Vocabulary](brand/screenshots/vocabulary.webp) | ![Settings](brand/screenshots/settings.webp) |

A local video library and player with categories, tags and playlists. Paste a YouTube link (video or playlist) and
Oly downloads it with yt-dlp, fetches Persian/English subtitles, **generates English subtitles with a local
speech-to-text model when none exist**, and translates English to Persian on demand. The player shows Persian (RTL) and
English subtitles at the same time.

* Backend: Python 3.12, FastAPI, SQLite (plain SQL), faster-whisper, yt-dlp
* Frontend: Vue 3 + Vite + TypeScript, Persian-first RTL UI (Vazirmatn bundled), English switch
* Desktop: Tauri 2 shell around the same backend and frontend, installers for Windows, macOS and Linux
* Runs on `127.0.0.1` by default (optional, token-protected LAN access). The API is plain HTTP/JSON + SSE.

## Features

| Area | What you get |
|---|---|
| Library | Categories, tags, playlists (YouTube playlists recreated), continue watching, watched markers, filters kept in the URL (unwatched, in progress, watched, under 20 min, Persian subtitles, comprehension), Ctrl+K command palette, search across every subtitle |
| Download | YouTube video or playlist via yt-dlp, channel/playlist subscriptions with a background checker, cookie helper for the bot check |
| Subtitles | Manual or auto YouTube captions rebuilt into sentence-aligned cues from word timing; local Whisper when no English exists; Persian translation (Google, Ollama, OpenRouter, Gemini) |
| Player | Playlist autoplay with a 5 s cancelable countdown, Persian (RTL) and English at once, bilingual transcript, sync offset, cue editor, bookmarks, chapters, seek-bar previews, cinema glow, mini player, audio-only mode with sleep timer |
| Learning | Click a word for its meaning, vocabulary with spaced-repetition flashcards, word colours (new / learning / known), comprehension score per video, sentence repeat, auto-pause, blurred Persian until you ask, Anki export with audio and image |
| AI | Summary article with clickable timestamps, generated chapters, per-task model picker with prices and recommendations |
| Stats | `/stats`: watch time per day (30 days), words saved and reviewed, review streak, known words, top channels |
| Export | Anki deck (.apkg), MP3 of a video, summary as Markdown, subtitles as SRT or VTT (optionally with your sync offset), MKV with Persian + English soft subtitles (stream copy) |
| Phone | Optional LAN access with a QR token, installable PWA |

## Project layout

| Folder | What it is |
|---|---|
| `backend/` | The engine: FastAPI app, job queue, yt-dlp, speech-to-text, translation, learning features (Python) |
| `frontend/` | The app UI (Vue 3, TypeScript), also served as an installable PWA |
| `desktop/` | Tauri 2 desktop shell, installers and tray (Rust) |
| `extension/` | Browser extension that hands YouTube cookies to Oly for the bot check |
| `landing/` | The oly.ir website (static, fa and en) and its deploy script |
| `brand/` | Logo, icons, cover and screenshots (`scripts/render_brand.sh` renders them) |
| `docs/` | Packaging and release notes |

## Install

Download the installer for your system from the [Releases page](https://github.com/TheServat/pardeh/releases) and check it
against `SHA256SUMS` if you like. The installers include everything (ffmpeg, the downloader, the speech engine code); speech
and translation models are downloaded on first use into your data folder. Expect a download of a few hundred MB.

| System | File | Notes |
|---|---|---|
| Windows 10/11 | `Oly_<version>_windows-x64-setup.exe` (or `.msi`) | Installs for the current user, no administrator rights needed |
| macOS, Apple silicon | `Oly_<version>_macos-arm64.dmg` | Drag Oly to Applications |
| macOS, Intel | `Oly_<version>_macos-x64.dmg` | Drag Oly to Applications |
| Linux | `Oly_<version>_linux-x64.AppImage` or `.deb` | Ubuntu 22.04 or newer and similar |

* **Windows SmartScreen:** releases that are not code signed show "Windows protected your PC". Click *More info*, then
  *Run anyway*.
* **macOS first run (unsigned builds):** open the `.dmg`, drag Oly to Applications, then right-click the app, choose
  *Open*, and confirm. If macOS says the app is damaged, run `xattr -dr com.apple.quarantine /Applications/Oly.app` once.
* **Linux AppImage:** make it executable and run it: `chmod +x Oly_*.AppImage && ./Oly_*.AppImage`. For the `.deb`:
  `sudo apt install ./Oly_*.deb`.

Oly keeps its library, database and downloaded models in the system application-data folder (`%APPDATA%\Oly`,
`~/Library/Application Support/Oly`, `~/.local/share/Oly`). Set `OLY_DATA` (or `PARDEH_DATA`) to use another folder. A data folder from the earlier name "Pardeh" is copied once on first start and left in place. Logs are in the system log folder (the start-up error screen has an "Open logs" button). Closing the window keeps Oly running in the tray
so downloads continue; use the tray icon's *Quit* to exit. The desktop app listens on this computer only; phone access over
Wi-Fi is available when you run it from source.

Building installers yourself and publishing releases: [docs/packaging.md](docs/packaging.md).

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

* yt-dlp needs a JavaScript runtime: `uv sync` installs the `deno` PyPI package into the venv, and Oly puts the venv
  `Scripts` folder on PATH for yt-dlp. Settings shows whether deno is found.
* `bgutil-ytdlp-pot-provider` (PO-token plugin) is installed. For the strongest results also run its token server
  (Docker: `docker run --name bgutil -p 4416:4416 -d brainicism/bgutil-ytdlp-pot-provider`).
* "Sign in to confirm you're not a bot": give Oly cookies from a **secondary Google account**:
  Settings -> YouTube cookies (upload/paste `cookies.txt`, or use the companion extension in `extension/`).
  Cookies are stored in `data/cookies.txt`, never logged and never returned by the API.
* YouTube changes often: Settings -> "Update downloader" upgrades yt-dlp and the plugin without restarting.

## Models (not downloaded during development)

Defaults are the large production choices; development tested with small ones.

```powershell
# Speech to text: faster-whisper downloads the model on first use into data/models/whisper.
# Default `large-v3-turbo` (int8, fits 4 GB VRAM, ~1.6 GB download). Small ones for quick tests: base (~145 MB), small (~480 MB).
# Choose model/device/compute type in Settings.

# Translation: Ollama (default provider, model `translategemma`)
ollama pull translategemma
```

Subtitle policy: manual YouTube subtitles first; otherwise YouTube's auto-captions (`en-orig`) cleaned into proper cues;
Whisper only when no English exists (and per video on request). YouTube's machine-translated Persian is kept as a separate
track; Oly's own translation is preferred, switchable in the player's CC menu.

## Translation providers (Settings)

| Provider | Notes |
|---|---|
| Ollama (local, default) | `ollama pull translategemma`; set URL/model in Settings |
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
  (raises "not implemented"); faster-whisper is complete.
* Whisper on this machine's GPU needs the `cuda` extra; without it `auto` falls back to CPU int8.
* Changing the storage folder does not move existing files.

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

## Brand

`brand/mark.svg` is the Oly mark (the "O" drawn as a speech bubble around a play symbol; readable down to 16 px),
`brand/mark-mono.svg` its single-colour variant, `brand/cover.html` the cover image and `brand/screenshots/` the app
screenshots (taken from original demo content). `bash scripts/render_brand.sh` renders both with headless Edge/Chrome and installs
the favicon and PWA icons in `frontend/public`; bump `CACHE` in `frontend/public/sw.js` when an icon changes.

## License

Copyright (c) 2026 Sajjad Servatjoo. **All rights reserved.** The source is published for viewing only; using, copying,
modifying or distributing it requires written permission. See [LICENSE](LICENSE) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Download only content you have the right to download.
