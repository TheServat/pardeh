# Packaging and releases

Oly (internal package name `pardeh`) ships as a desktop app: a small Tauri 2 shell (`desktop/`) that starts the Python backend as a sidecar and shows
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
  *Try again* and *Open logs*.
* **Token gate.** With a token set (`OLY_TOKEN`), even loopback requests need the cookie (or the `x-pardeh-token` header), so
  another program on the machine cannot use the API. Exempt: `/api/health` and the extension's own `POST /api/cookies`.
  Without the variable (development, source runs) behaviour is unchanged. The existing LAN rules and Host/Origin checks
  still apply. The desktop app never binds beyond loopback.
* **Stopping.** The shell asks the engine to exit through `POST /api/desktop/shutdown`, waits 8 s, then kills the process
  tree. If the shell crashes: on Windows it runs inside a job object with kill-on-close; on macOS/Linux the engine runs in
  its own process group and exits when `OLY_PARENT_PID` disappears.
* **Single instance, tray, window state.** A second launch focuses the first. The tray has *Open* and *Quit*; closing the
  window hides it to the tray (without a tray icon it quits). Window size and position are remembered.
* **Data folder.** `OLY_DATA` (or `PARDEH_DATA`), else `desktop.json` in the app config folder (`{"data_dir": "D:\\Oly"}`), else
  the OS application-data folder `Oly`. Never inside the install directory. Models are downloaded at runtime into
  `<data>/models`. On first start the engine copies an existing `Pardeh` data folder to `Oly` (atomic, never deleted,
  skipped once `Oly` exists). All `OLY_*` variables are aliases of the original `PARDEH_*` ones; `OLY_*` wins.
* **Logs.** `backend.log` (and the previous run as `backend.log.1`) in the OS log folder of the app (`ir.oly.app`), which
  the error screen's *Open logs* button opens.
* **Tools.** The engine puts `<bundle>/ffmpeg` and `<bundle>/tools` (deno) first on `PATH`, so the bundled ffmpeg wins and
  a system ffmpeg is the fallback (`PARDEH_FFMPEG_DIR` overrides the folder). The yt-dlp "Update downloader" button is
  disabled in the frozen app (it cannot modify its own files); a new Oly release carries the newer yt-dlp.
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
python scripts/build_sidecar.py --ffmpeg-dir .cache/ffmpeg/<target>   # frontend + PyInstaller + deno + ffmpeg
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
3. `.github/workflows/release.yml` builds Windows (NSIS `.exe` + `.msi`), macOS arm64 and Intel (`.dmg`) and Linux
   (`.AppImage` + `.deb`), and creates a **draft** release with all files, `SHA256SUMS` and, when signing is configured,
   `latest.json`. Review the draft and publish it.

*Run workflow* (workflow_dispatch) builds everything and keeps the installers as workflow artifacts without releasing.
The macOS Intel job uses `macos-15-intel` because GitHub retired `macos-13`.

### Optional secrets

Everything is optional; without them the installers are unsigned and there is no auto-update.

| Purpose | Secrets |
|---|---|
| Auto-update (`latest.json`, tray *Check for updates*) | `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `TAURI_UPDATER_PUBKEY` (create the pair with `npx tauri signer generate`) |
| Windows code signing | `WINDOWS_CERTIFICATE` (base64 `.pfx`), `WINDOWS_CERTIFICATE_PASSWORD` |
| macOS signing and notarization | `APPLE_CERTIFICATE` (base64 `.p12`), `APPLE_CERTIFICATE_PASSWORD`, `APPLE_SIGNING_IDENTITY`, `APPLE_ID`, `APPLE_PASSWORD` (app-specific), `APPLE_TEAM_ID` |

The update key must never change once users have the app; keep a backup. Releases signed for updates need a published
(not draft) release before `releases/latest/download/latest.json` resolves.

## Size and known limits

* The engine folder is large (about 800 MB unpacked: ctranslate2, onnxruntime, PyAV libraries); installers compress it.
* CUDA libraries are not bundled; GPU speech recognition needs a source install (`uv sync --extra cuda`).
* Unsigned macOS and Windows builds trigger the first-run warnings described in the README.
