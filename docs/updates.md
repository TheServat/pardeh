# Updates

The desktop app updates itself from the GitHub Releases of `TheServat/pardeh`. Every update is signed; the app refuses
to install anything whose signature does not verify against the public key built into it.

## What the user sees

* **Quiet checks.** About a minute after start and then every ~6 hours (plus a few minutes of random spread). A check that
  fails, for example offline, is silent: no toast, no banner. *Settings > Updates > Check for updates* is the only place
  that reports "could not reach the update server".
* **A small banner** appears only when there is something to act on: *Version X is available* (with the release notes
  as plain text), the download progress, *Version X is ready, Restart to update*, or a failed download/install.
  *Later* hides it for that version.
* **Automatic download** (Settings, on by default). A found update downloads in the background while the user works. With
  it off the banner offers a *Download* button. Either way **installing is always the user's click**.
* **Never interrupts work.** If jobs are running or a video is playing, *Restart to update* first asks for confirmation;
  unfinished jobs resume after the restart (the queue is persisted). A download in the background never touches playback.
* The tray menu has *Check for updates*; it brings the window forward and the banner shows the result.

## How it works

```
page (Vue)  --invoke-->  Rust shell (updater.rs + update_machine.rs)  --HTTPS-->  github.com/.../latest.json + signed package
```

* `desktop/src-tauri/src/update_machine.rs` is a pure state machine (`idle, checking, up_to_date, available,
  downloading, ready, installing, failed`) with unit tests. Rules: **single flight** (a second check or download while
  one runs returns the current state), **stale results ignored** (every run has a generation number), and install is only
  possible from `ready`.
* `updater.rs` connects it to `tauri-plugin-updater`. The package is downloaded completely **into memory** and its
  minisign signature is verified before anything on disk changes; it is verified again at install. A failed, cut or
  stalled download (no data for 90 s) leaves the installed version untouched and can be retried.
* Install: the engine (the PyInstaller sidecar) is stopped cleanly first, then the installer runs (Windows NSIS in
  *passive* mode: a small progress window, no questions) and the app restarts. The installer ships the new engine inside
  the same package, so the sidecar always updates together with the shell. If the install fails, the engine is started
  again and the current version keeps working; the banner says so.
* `frontend/src/lib/updater.ts` mirrors the shell's snapshots (a sequence number rejects older ones), schedules the
  checks, starts the automatic download and asks before an install that would interrupt work. Two windows or two clicks
  end up on the same shell state, so there is never a second download.
* Endpoint: only `https://github.com/TheServat/pardeh/releases/latest/download/latest.json` (`tauri.conf.json`,
  `plugins.updater`). `latest` skips drafts and pre-releases: a release becomes visible to the apps when you publish the
  draft.
* IPC: the page is served by the local engine on a random loopback port, so it gets its own capability
  (`capabilities/app.json`) that allows **only** the named update and speech commands from `http://127.0.0.1:*` and
  `http://localhost:*`. No core, fs, shell or updater-plugin permission is granted to it.

### The engine's own "update downloader" route

`POST /api/system/update-downloader` (loopback only) is **not** an app updater: it updates yt-dlp, which YouTube breaks
often, without waiting for an Pisheyar release. `GET /api/system/downloader` reports the state, `POST /api/system/downloader/check`
compares with PyPI, `POST /api/system/downloader/revert` returns to the bundled copy. The update runs in the background, one at a
time (a second click gets the running job); the UI polls and maps the `ytd_*` error codes to fa/en texts.

* Source install: pip upgrade, as before.
* Frozen app: the engine downloads the newest pure-Python `py3-none-any` wheel of yt-dlp (and of yt-dlp-ejs when the pinned
  version differs from the bundled one) from PyPI over HTTPS, verifies the sha256 PyPI publishes, unpacks it defensively into
  `<data>/ytdlp/versions/<version>-<id>/`, runs `--selftest-ytdlp <dir>` in a separate process with the engine's own interpreter
  (version, YouTube extractor, `YoutubeDL()`), and only then switches `<data>/ytdlp/current.json` with an atomic replace. The
  previous release is kept, older ones are deleted. A failed test leaves everything as it was.
* At run time `adapters/ytdlp_override.py` puts a finder first on `sys.meta_path` (ahead of PyInstaller's FrozenImporter) for
  `yt_dlp` and `yt_dlp_ejs`; modules missing from the override are never filled from the bundled copy. If the override fails to
  import, the bundled copy is used, the release is marked bad in the pointer and the UI says so.
* A new release is swapped in only while no yt-dlp call is running (at the start of the next call), otherwise at the next start.
* The sha256 and the file link come from the same HTTPS answer: this guards against a corrupt or swapped download, not a
  compromised PyPI account (the trust `pip install` places in PyPI). HTTP(S)_PROXY from the environment is honoured.

## Release signing (one-time setup for the owner)

1. **Key pair** (already created on the owner's machine): `npx tauri signer generate -w <file> -p <password>` in
   `desktop/`. The private key is `C:\Users\<you>\.oly-keys\oly-updater.key` (password in `oly-updater.password.txt`
   next to it). **Keep both outside the repository and back them up.** If they are lost, installed apps can never be
   updated again (they only trust this key); you would have to ship a new installer with a new public key.
   The public key is in `desktop/src-tauri/tauri.conf.json` (`plugins.updater.pubkey`); it is not secret.
2. **GitHub secrets** (repository Settings > Secrets and variables > Actions):

   | Secret | Value |
   |---|---|
   | `TAURI_SIGNING_PRIVATE_KEY` | the full text of `oly-updater.key` |
   | `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` | the text of `oly-updater.password.txt` |

   Optional, unrelated to updates: `WINDOWS_CERTIFICATE*` and `APPLE_*` (see [packaging.md](packaging.md)).
3. **Release**: `python scripts/bump_version.py 0.2.0`, commit, `git tag v0.2.0 && git push origin dev v0.2.0`. The
   workflow signs every installer, writes `latest.json` (a signed artifact for **all four platforms** is required,
   otherwise the release job fails instead of publishing a partial manifest) and creates a **draft** release. Review it,
   then **publish** it: only then do running apps see it.
4. A tag build without the secrets fails immediately with a clear message. A manual run (*workflow_dispatch*) without
   them builds unsigned installers without updater artifacts, for testing the installers only.

### Checking an update by hand

Install version N, publish N+1 as described above, open the app: *Settings > Updates > Check for updates*. To try the
flow without publishing, serve a `latest.json` over HTTPS and temporarily point `plugins.updater.endpoints` at it in a
local build (never commit that).
