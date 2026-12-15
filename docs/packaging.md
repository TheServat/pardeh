# Packaging and releases

Pisheyar (internal package name `pardeh`) ships as a desktop app: a small Tauri 2 shell (`desktop/`) that starts the Python backend as a sidecar and shows
it in a native window.

```
Tauri shell (Rust)  --starts-->  pardeh-backend (PyInstaller onedir)  --serves-->  frontend_dist (Vue build)
   window + tray                  uvicorn on 127.0.0.1:<free port>                  + ffmpeg/, tools/deno
```

## How it fits together

* **Start-up.** The shell picks a free loopback port and a random 256-bit token, starts the engine with `OLY_PORT`,
  `OLY_TOKEN`, `OLY_HOST=127.0.0.1`, `OLY_PARENT_PID` (and `OLY_DATA` only for an explicit override), polls `/api/health`, then opens
  `/__launch?t=<token>` in the window. That request sets an HttpOnly cookie and redirects to the app. While this happens
  the window shows the bundled start-up screen (`desktop/ui/`); if the engine fails, the same screen shows the reason with
  *Try again* and *Open logs*. Each failure has a code (`BackendError::code`) that the screen explains in Persian and English:
  `port_unavailable` (the engine exits with code 74 when its port cannot be bound, and the shell retries up to six times with
  a new random port, never reusing one that failed; Hyper-V/WSL reserved ranges and port races end up here),
  `loopback_blocked` (the engine log says it serves, yet loopback does not answer for 20 s: antivirus or a network filter;
  the screen asks the user to allow Pisheyar in the antivirus), `already_running`, `timeout`, `exited`.
* **Stable loopback port.** The shell saves one preferred port per user (`loopback_port` in the app config folder, picked once at random
  in 20000-47999) and tries it first on every launch, so things paired with the engine (the browser extension) keep working
  after a restart. If it is taken or reserved, a random free port is used for that run and the saved one is kept. The
  engine gets `OLY_PORT` (actual) and `OLY_PORT_PREFERRED`; `GET /api/health` returns `port` and `preferred_port`, and
  `mcp/engine.json` the actual port. Security is unchanged: per-launch token, health proof (an impostor on the port cannot
  answer it), Host/Origin checks. A second engine on the same data folder still exits with code 73 before binding anything
  (`engine.lock`, released by the OS on a crash, so there is no stale lock).
* **Token gate.** With a token set (`OLY_TOKEN`), even loopback requests need the cookie (or the `x-pardeh-token` header), so
  another program on the machine cannot use the API. Exempt: `/api/health` and the extension's own `POST /api/cookies`.
  Without the variable (development, source runs) behaviour is unchanged. The existing LAN rules and Host/Origin checks
  still apply. The engine's own listener is loopback only; the only other listener is the opt-in, token-protected LAN listener (see
  `docs/discover.md`, which also describes the firewall check and the one-click "Allow Pisheyar on my network" fix).
* **Stopping.** The shell asks the engine to exit through `POST /api/desktop/shutdown`, waits 8 s, then kills the process
  tree. If the shell crashes: on Windows it runs inside a job object with kill-on-close; on macOS/Linux the engine runs in
  its own process group and exits when `OLY_PARENT_PID` disappears.
* **Single instance, tray, window state.** A second launch focuses the first. The tray has *Open* and *Quit*; closing the
  window hides it to the tray (without a tray icon it quits). Window size and position are remembered.
* **Data folder.** `OLY_DATA` (or `PARDEH_DATA`), else `desktop.json` in the app config folder (`{"data_dir": "D:\\Pisheyar"}`), else
  the OS application-data folder `Oly` (the folder keeps the product's original name on purpose, so a library created before the rename to Pisheyar is found as is). Never inside the install directory. Models are downloaded at runtime into
  `<data>/models`. On first start the engine copies an existing `Pardeh` data folder to `Oly` (atomic, never deleted,
  skipped once `Oly` exists). All `OLY_*` variables are aliases of the original `PARDEH_*` ones; `OLY_*` wins.
* **Rename from Oly (Windows installer, Linux package).** Tauri names the install folder, the Start-menu entry and the uninstall
  registration after `productName`, so the first Pisheyar installer would sit beside an old `Oly` install. `installer/hooks.nsh`
  therefore stops the old engine and runs the old uninstaller silently (`/S /UPDATE`, which keeps app data) before copying;
  the data in `%APPDATA%\Oly` and `ir.oly.app` is never touched. The `.deb` declares `Conflicts`/`Replaces: oly`. Firewall
  rules named `Oly (local network)` are removed the next time the local-network fix runs.
* **Logs.** `backend.log` (and the previous run as `backend.log.1`) in the OS log folder of the app (`ir.oly.app`), which
  the error screen's *Open logs* button opens.
* **Tools.** The engine puts `<bundle>/ffmpeg` and `<bundle>/tools` (deno) first on `PATH`, so the bundled ffmpeg wins and
  a system ffmpeg is the fallback (`PARDEH_FFMPEG_DIR` overrides the folder). The yt-dlp "Update downloader" button is
  disabled in the frozen app (it cannot modify its own files); a new Pisheyar release carries the newer yt-dlp. `<bundle>/tinyasr` holds
  the `oly-tinyasr` speech helper (1 MB, built from `engines/tinyasr-cli` by `scripts/build_tinyasr.py` on every release runner, then
  `build_sidecar.py --tinyasr-dir`); `OLY_TINYASR` overrides its path. See [models.md](models.md).
* **Version.** `VERSION` at the repo root is the single source. `python scripts/bump_version.py 0.2.0` rewrites it and
  every mirror (pyproject, uv.lock, both package.json files, package-lock, tauri.conf.json, Cargo.toml/lock);
  `--check` verifies them (CI and the release run it). The backend reads `VERSION` (bundled in the frozen app) for
  `--version`, `/api/health` and the OpenAPI version.

## Build locally

Common requirements: [uv](https://docs.astral.sh/uv/), Node 20+, Python 3, [Rust](https://rustup.rs) (stable).
Per OS: Windows needs the Visual Studio C++ Build Tools (Desktop development with C++) and WebView2 (present on
Windows 10/11); macOS needs Xcode command line tools and `brew install nasm` (Intel only, for the ffmpeg build); Linux needs
`libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev libssl-dev libxdo-dev patchelf build-essential`.

```bash
cd backend && uv sync --frozen && cd ..
python scripts/fetch_ffmpeg.py                      # pinned LGPL ffmpeg, SHA256 verified; prints the folder
python scripts/build_tinyasr.py                     # builds the speech helper with cargo; prints the folder
python scripts/build_sidecar.py --ffmpeg-dir .cache/ffmpeg/<target> --tinyasr-dir .cache/tinyasr/<target>   # frontend + PyInstaller + deno + ffmpeg
python scripts/smoke_sidecar.py                     # start the engine and check health, UI, ffmpeg, deno, shutdown
cd desktop && npm ci && npx tauri build             # installers in desktop/src-tauri/target/release/bundle
```

`<target>` is `windows-x64`, `linux-x64`, `macos-arm64` or `macos-x64`. The macOS ffmpeg is compiled from source (a few
minutes). Use `npx tauri dev` for a development window; set `PARDEH_BACKEND_BIN` to point at a different engine.
Regenerate icons from `brand/mark.svg` with `npm run icons` in `desktop/` and the installer bitmaps with
`python scripts/make_installer_art.py` (needs Pillow).

## Release

1. `python scripts/bump_version.py 0.2.0`, commit.
2. `git tag v0.2.0 && git push origin dev v0.2.0` (the tag must equal `v` + `VERSION`; the workflow checks it).
3. `.github/workflows/release.yml` builds Windows (NSIS `.exe` + `.msi`), macOS arm64 (`.dmg`) and Linux
   (`.AppImage` + `.deb`) and Android (one signed APK per ABI, `Pisheyar_<version>_<abi>.apk` for `arm64-v8a`,
   `armeabi-v7a` and `x86_64`), and creates a **draft** release with all files, `SHA256SUMS` and, when signing is configured,
   `latest.json` (signed for every platform). Review the draft and publish it: running apps update from the published release.

*Run workflow* (workflow_dispatch) builds everything and keeps the installers as workflow artifacts without releasing.
There is no Intel macOS installer: onnxruntime, which speech recognition needs, no longer ships macOS x86_64 wheels.
Apple Silicon builds on `macos-15`.

### Secrets

The updater signing key is **required** for a tag release (see [updates.md](updates.md) for the one-time setup); the
certificates are optional.

| Purpose | Secrets |
|---|---|
| Auto-update signatures and `latest.json` (required for a release) | `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` (the public key is in `tauri.conf.json`) |
| Windows code signing (optional) | `WINDOWS_CERTIFICATE` (base64 `.pfx`), `WINDOWS_CERTIFICATE_PASSWORD` |
| Android release signing (required for a tag release) | `OLY_ANDROID_KEYSTORE_B64` (base64 of the `.jks`), `OLY_ANDROID_STORE_PASSWORD`, `OLY_ANDROID_KEY_PASSWORD`, `OLY_ANDROID_KEY_ALIAS` |
| macOS signing and notarization (optional) | `APPLE_CERTIFICATE` (base64 `.p12`), `APPLE_CERTIFICATE_PASSWORD`, `APPLE_SIGNING_IDENTITY`, `APPLE_ID`, `APPLE_PASSWORD` (app-specific), `APPLE_TEAM_ID` |

The update key must never change once users have the app; keep a backup. The same holds for the Android key: an APK
signed with another key cannot update the installed app, so the workflow checks every APK against the certificate's
SHA-256 (`OLY_ANDROID_CERT_SHA256` in the workflow) and fails otherwise. The APK `versionCode` is derived from `VERSION`
(major*10000 + minor*100 + patch), so it grows with every release. The obfuscation symbols are kept as a workflow
artifact (`android-debug-symbols`, 90 days) for reading crash stacks; they are never published. The manifest is only found once the release is published
(not a draft): `releases/latest/download/latest.json` resolves to the latest published release.

## Size and known limits

* The engine folder is large (about 600 MB unpacked: ctranslate2, onnxruntime, ffmpeg, deno, llama.cpp); installers compress it. Size rules: one copy of each native library (`backend/pardeh.spec` drops the duplicates PyInstaller finds), a shared FFmpeg build on Windows (ffmpeg and ffprobe share one set of DLLs), only the llama.cpp libraries `llama-server` loads, and no PyAV (speech recognition decodes audio with the bundled ffmpeg through `pardeh/adapters/pcm.py`). Do not compress binaries with UPX (antivirus false positives).
* CUDA libraries are not bundled; GPU speech recognition needs a source install (`uv sync --extra cuda`).
* Unsigned macOS and Windows builds trigger the first-run warnings described in the README.

## Licences and notices

* **Licence.** The desktop app is GPL-3.0-or-later (`LICENSE`, copyright Sajjad Servatjoo); the Hub (`hub/`) is a separate proprietary
  service (`hub/LICENSE`) that the app reaches only over HTTP. SPDX identifiers are set in `backend/pyproject.toml`, both
  `package.json` files, `Cargo.toml` and `tauri.conf.json`. The Windows installer shows the GPL text.
* **Why GPL.** `bgutil-ytdlp-pot-provider` is GPL-3.0 and the `oly-tinyasr` helper is GPL-3.0-or-later, so the combined work can only be
  distributed under GPL-3.0-or-later (the PyAV wheels, which bundle x264 and x265, are no longer shipped). Everything else in the bundle is permissive or LGPL/MPL and compatible. The standalone `ffmpeg` and
  `ffprobe` stay the LGPL build (separate programs). NVIDIA's cuDNN stub inside the ctranslate2 Windows wheel is removed in
  `backend/pardeh.spec`; the CUDA runtime is never bundled.
* **Notices.** `python scripts/gen_notices.py` writes `THIRD_PARTY_NOTICES.md` from `backend/uv.lock` (licences from the installed
  metadata, so run it through `uv run`), `frontend/package-lock.json` and `cargo metadata`, plus the hand-written
  `packaging/notices-manual.md` (bundled binaries, source offer, models). `build_sidecar.py` runs it with `--texts --strict`
  (full licence texts, Rust required) and puts `LICENSE` and the file next to the engine, so every installer ships them; the engine serves
  them at `GET /api/licenses` for Settings > About > Licences.
* **Policy check.** `gen_notices.py --check` exits 1 for any licence not on the allow-list (GPL-2.0-only, CC-BY-NC, SSPL, BUSL,
  proprietary and unknown licences are refused). CI runs it for Python and npm on every push and for Rust in the desktop job; the
  release build runs it again. Add a reviewed exception to `REVIEWED` in the script, with the reason.
* **Source offer.** <https://github.com/TheServat/pardeh> (a tag per release) plus the written offer in the notices.

## Browser extension in the installer

`desktop/src-tauri/tauri.conf.json` bundles the repo folder `extension/` as the resource `extension/` (next to
`pardeh-backend/` in the install folder, for example `%LOCALAPPDATA%\Pisheyar\extension`). The engine finds it at
`<resource dir>/extension` (`services/browserext.py`, override with `OLY_EXTENSION_DIR`) and shows the real path in
Settings. A signed Firefox build, when `scripts/sign_firefox_ext.py` produced one (`extension/oly-cookies.xpi`), is
picked up the same way. Install flow, pairing design and store publishing: `extension/README.md`.
