# Pisheyar mobile (Flutter, Android first)

The phone companion of the desktop app. The owner generates and translates subtitles for a YouTube video on the desktop;
later, on the phone, the app lists "my videos" and plays the same video in the **official YouTube IFrame player** with
those subtitles drawn on top, English and Persian together. Nothing is downloaded or extracted from YouTube: the video
plays inside YouTube's own embedded player (package `youtube_player_iframe`), with its own controls, and the app only reads
the player clock.

Code: `mobile/`. Android builds today; iOS is structured in (`mobile/ios/`, no platform-specific Dart) but not built or tested.

## What it does (v1)

- **Sign in with the Hub**, Google included, through the Hub's device flow in the system browser (Custom Tabs). The token is
  kept in `flutter_secure_storage` (Android Keystore). Sign out revokes the token and clears per-account data; any 401 returns
  to the sign-in screen.
- **My videos**: thumbnail (YouTube's public thumbnail URL), title, channel, duration, languages and watch progress; pull to
  refresh; empty, offline (saved list) and error states. The library copy and every subtitle track fetched once are saved on the phone.
- **Player**: subtitles synced to the player time (binary search over cues), modes dual / English / Persian / off, Persian
  right to left in Vazirmatn, adjustable size and position, fullscreen landscape. Tapping a word pauses the video and shows a
  card with the word and the translation of its line. The playback position is saved (throttled) and synced to the Hub
  `positions` collection, so the desktop sees it, and the other way round.
- **Community subtitles** (fallback): when the Hub has public tracks for the video, the player's "Community subtitles" sheet can
  switch to them.
- fa and en UI (default fa, RTL), light and dark themes from `frontend/src/styles/tokens.css`, semantics labels, 48 dp touch
  targets, AA contrast for text.

## Architecture

```
mobile/lib/
  core/    config (servers), net (ApiClient, ApiException, CancelToken), storage (LocalStore, TokenStore)
  domain/  entities, Cue lookup (binary search), WebVTT parser, Hlc, PositionBook (pure merge logic)
  data/    hub_api + hub_models (the ONLY files that know wire shapes), repositories (auth, videos, subtitles,
           prefs), PositionSync
  ui/      Riverpod providers and controllers, screens, widgets, player (port, overlay, word card, saver), theme, l10n
```

State management is Riverpod (`Notifier`/`AsyncNotifier`); there is one provider file (`ui/providers.dart`) and one auth
state machine (`ui/auth_controller.dart`).

**One data layer.** Every Hub payload is parsed in `data/hub_models.dart` and every endpoint is one method of
`data/hub_api.dart`. Changing a server shape means touching those two files; the repositories and UI use domain entities.

**HTTP (`core/net/api_client.dart`)** is the only code that talks HTTP:

- per-attempt timeout (15 s, 8 s for refreshing an already saved subtitle) that aborts the request;
- bounded retry (3 attempts) with full jitter for network errors, timeouts, 429 and 502 to 504, honouring `Retry-After`;
  POSTs are retried only when idempotent (sync push carries an `Idempotency-Key`);
- server failover: `https://pisheyar.com` first, then `https://pisheyar.yaadestan.ir` (API only, no Cloudflare), the working one is
  remembered for the session;
- cancellation: providers cancel their `CancelToken` when disposed (screen closed), which aborts the in-flight request;
- stale-response guard: a generation counter in the list and subtitle controllers, so an older answer never overwrites a newer one;
- body size cap (2 MB for JSON and subtitle files, checked on the declared length and while streaming);
- JSON is validated at the boundary (`hub_models.dart`): wrong types are rejected, bad list items are skipped, strings are
  bounded, `video_ref` must be `yt:<11 chars>`, only https thumbnail URLs are kept;
- TLS uses the system trust store (the default `http.Client`); the token is added in one place and is never logged (the app
  has no logging of headers or bodies); cleartext traffic is disabled in the Android manifest.

**Sync (`data/position_sync.dart`, `domain/position_book.dart`)** follows `docs/hub.md` "Sync protocol": hybrid logical
clock stamps, last writer wins by `(hlc, device_id)`, the cursor only moves forward, tombstones are ignored for positions,
pushes are idempotent. A save never waits for the network. `sync()` is single-flight (pull, then push). A record edited while a
push is in flight stays dirty. A push that died keeps its idempotency key and the retry reuses it. A remote stamp more than a
day in the future is ignored for the local clock. The record id is a UUID v5 of the video ref, or the id the desktop already
used for that video.

**Player (`ui/player/`)**: `PlayerPort` is the seam between the screen and the player (`YoutubePlayerPort` in production, a
fake in widget tests). Position is polled at 4 Hz from the IFrame API. `PositionSaver` writes at most every 10 s while playing,
on pause, when the app goes to the background and when the screen closes, and asks for a network sync at most every 30 s and
on those same events (throttle plus flush; a plain debounce would never fire during continuous playback).

## Player, motion and adaptive layout

Player: the app hides the YouTube controls (`showControls: false`) and draws its own, which fade out after 3 s of
playback and stay while paused. Double-tap the left or right half seeks -10 s / +10 s, a horizontal swipe on the subtitle
area jumps to the previous or next line, "loop line" repeats the current cue, the transcript sheet follows playback and
a tap seeks. Subtitles have a mode (dual, en, fa, off), size, position and a style (background box or shadow). Tapping a
word pauses and opens the word card as a bottom sheet with a spring animation. Haptics accompany mode changes and seeks.
Motion respects `MediaQuery.disableAnimations`: no spring, no route transitions, and the brand background (drifting en/fa
words) is drawn static. The brand background only appears on non-reading screens (splash, sign-in, empty/error states).
Lists show skeleton loaders; the list thumbnail flies into the player with a Hero.

Breakpoints (by window width, see `lib/ui/layout/adaptive.dart`):

| Class | Width | Navigation | List | Player |
|---|---|---|---|---|
| compact | < 600 dp | bottom bar | 1 column | video on top, options below (scrolls); landscape: video alone, full bleed |
| medium | 600 - 840 dp | rail | grid, 1-2 columns | column with inline transcript; landscape >= 720: video beside the transcript/options |
| expanded | > 840 dp | rail | list and player side by side | video + transcript side by side |
| TV | Android TV (leanback UI mode) | rail | as expanded | as expanded, 10-foot sizes |

Rotation keeps the player: the video stage has a `GlobalKey`, so the controller, position, subtitle selection and mode
survive a layout change. Safe areas (notches, foldable hinges) are respected everywhere.

Android TV: detected natively (`oly/device` channel, `UiModeManager`), or forced with `--dart-define=OLY_TV=true`. The
manifest declares the leanback launcher intent and a banner, and touchscreen as not required. The UI uses 5% overscan
padding, 1.25x text and 1.4x subtitle scale, visible focus rings and `FocusTraversalGroup`s. Remote keys on the video:
select/play-pause toggles, left/right seek 10 s, up/down move focus to the controls or the subtitle words, media
next/previous jump a line, back closes sheets then the player. Sign-in shows the device code and a QR code for the
verification URL, so the user approves from a phone. Widget tests run at 360x640, 640x360, 800x1280, 1280x800 and
1920x1080 (TV), plus a remote focus test.

## Hub endpoints used

All of them are documented in `docs/hub.md` ("Private library", "Mobile client") and `hub/openapi.yaml` on the `hub-client`
branch. The app reads them in `data/hub_api.dart` and `data/hub_models.dart` only.

| Purpose | Call |
| --- | --- |
| Sign in | `POST /device/code` (`{name, platform: "android"}`), open `verification_uri?code=<user_code>`, poll `POST /device/token` (202 pending, 429 slow down, 400 `access_denied` / `expired_token`, 200 `access_token`) |
| Identity, sign out | `GET /me`, `POST /me/logout` |
| My videos | `GET /me/library?since=<server_seq>&limit=100` (changelog: items by `yt_id`, tombstones, `cursor`, `has_more`, `full_resync_required`). The app keeps a local copy and pulls only changes. Item: `video {title, channel, duration_s, thumbnail_url, languages, active{lang: track_id}, position_s, watched}`, `tracks[] {lang, track_id, hlc, deleted}` |
| Subtitles | `GET /me/library/videos/{yt_id}/tracks/{lang}/{track_id}` returns WebVTT. Downloaded again only when the track `hlc` in the list changed |
| Position sync | `GET /sync/pull`, `POST /sync/push` with an `Idempotency-Key`, collection `positions` (`{video_ref: "yt:<id>", position_s, watched, duration_s}`) |
| Community fallback | `POST /lookup` (`urls`), `GET /videos/{id}` (`tracks`), `GET /tracks/{id}/content` |

Assumptions and gaps:

- `positions` records are addressed by a v5 UUID the desktop derives from the natural key. The phone uses UUID v5 of
  `oly:positions:<video_ref>` in the URL namespace for a video it has not seen, and **reuses the record id from the pull** when
  the desktop already wrote one, so both sides converge on one record as long as the desktop has synced that video once. If
  the desktop derives ids differently and never synced a video, two records can exist; the desktop merges by `video_ref`.
- The library item also carries `position_s`; the list uses it until the sync pull delivers a newer local or remote record.
- Only YouTube videos with an 11-character id are listed (the player cannot play anything else).
- The `selected_forks`, `sync_offsets` (subtitle delay), `bookmarks`, `glossary_edits` and vocabulary collections are not read
  by v1. Subtitle offsets set on the desktop are therefore not applied on the phone yet.
- There is no dictionary or word translation endpoint, so the word card shows the same cue in the other language.
- Thumbnails: the library `thumbnail_url` is used only when its host is `i.ytimg.com` or `img.youtube.com`, otherwise the
  standard `https://i.ytimg.com/vi/<id>/hqdefault.jpg` is used.

## Run

```
cd mobile
flutter pub get
flutter gen-l10n                 # only after editing lib/ui/l10n/*.arb (flutter run/build also does it)
flutter run                      # a device or emulator
# development against another Hub (https only, a single server, no fallback):
flutter run --dart-define=OLY_API_BASE=https://hub.example.test
```

The dev override exists only through `--dart-define`; it is not readable from the UI or from storage.

## Test

```
cd mobile
flutter analyze
flutter test
```

Unit tests: cue lookup and WebVTT parsing, the HLC and position merge, the HTTP client (retry, failover, 401, timeout, cancel,
size cap), repositories against a fake HTTP client, position sync (idempotency, retry key reuse, single-flight, restart), auth
state machine. Widget tests: my-videos states and the player overlay with a mocked player (time sync, modes, RTL, word tap,
pause and resume, position save on leaving).

## Build

```
cd mobile
flutter build apk --debug        # build/app/outputs/flutter-apk/app-debug.apk
```

Release (small): `mobile/tool/build_release.sh` builds one APK per ABI (`build/app/outputs/flutter-apk/app-<abi>-release.apk`)
and an app bundle for the stores (`build/app/outputs/bundle/release/app-release.aab`). R8 shrinks and obfuscates the
Java/Kotlin code and drops unused resources (`android/app/proguard-rules.pro`), icons are tree-shaken, Dart symbols go to
`build/symbols` (keep that folder per release: `flutter symbolize -i <trace> -d build/symbols` makes crash traces readable).
Install the ABI that matches the phone, normally `arm64-v8a`. Pass `--dart-define=OLY_DEMO=true` for the demo build.
Only `assets/brand/` is bundled; the PNG sources for the launcher icons live in `assets/brand-src/`.

The Android SDK is expected at `ANDROID_HOME`; `flutter doctor` must be green for Android. The release build is signed
with the debug key until a real keystore is configured in `android/app/build.gradle.kts` (needed before any store upload).
To install on a phone: enable USB debugging, `flutter install`, or copy the APK and allow installs from the file manager.

Application id: `ir.oly.oly_mobile`. Icons come from `brand/` (`dart run flutter_launcher_icons` regenerates them).

## Known limits and next steps

- Thumbnails are loaded from YouTube's CDN each time (in-memory image cache only), so they are missing offline.
- Videos that the owner disabled embedding for cannot play in the IFrame player; the app shows "Open on YouTube".
- Sign-in needs the Hub's website host (`verification_uri`, normally pisheyar.com) to be reachable in a browser; the API itself
  also works through the fallback host.
- iOS is not built or tested. Needs a Mac, a bundle id, and the same device flow (no platform code involved).
- Fonts: Vazirmatn (SIL OFL 1.1, license in `mobile/assets/fonts/OFL-Vazirmatn.txt`).
