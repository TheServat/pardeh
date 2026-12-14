# Learning and viewing aids

Everything here lives in `backend/pardeh/api/learning.py` (routes), `services/{vocabulary,watching,cue_editor,sprites}.py`
and the frontend files named below. The schema is migration 4 in `adapters/db.py`.

## Transcript panel
`TranscriptPanel.vue` sits beside the player. Each row is an English cue with the Persian cues that overlap it
(`lib/transcript.ts`). Click a time to seek; the list follows playback and pauses for 4 s after the user
scrolls, then resumes (or press "Follow playback"). Search filters both languages. The panel collapses
(remembered in `localStorage`). Persian text uses `flatten` + `isolateLtr` from `lib/subtitleView.ts`.

## Word meanings and vocabulary
* Click an English word in the subtitle overlay or the transcript: playback pauses and `WordPopover.vue` shows
  the meaning from `GET /api/words/lookup?word=`. The translation provider is the configured one (free Google by
  default); the answer is cached per word and provider in `word_cache`. Concurrent lookups of one word hit the
  provider once, and the call has a 15 s timeout (503 on failure, nothing cached).
* "Save" calls `POST /api/vocabulary` with the word, its sentence, the Persian sentence, the video and the time.
  It is idempotent per (word, video, sentence).
* `/vocabulary` lists, searches, deletes and jumps to the moment (`/watch/:id?t=seconds`). "Review" is a flashcard
  session over due words. Scheduling is SM-2-lite (`domain/srs.py`): answers Again / Hard / Good / Easy change the
  ease (1.3-3.0) and the interval (days); Again returns after 10 minutes. `POST /api/vocabulary/{id}/review` carries
  `seen_reps`, so a retried or duplicated answer is ignored (`applied: false`).
* The provider used for meanings is chosen in one place, `lookup_provider()` in `api/learning.py` (it will follow the
  per-task setting `model_for("lookup")` once that exists).

## Sentence repeat, auto-pause, sync, bookmarks
| Key | Action |
| --- | --- |
| R | Repeat the current line (A-B loop on its cue) |
| A | Pause after each line (toggle, remembered) |
| `[` / `]` | Shift subtitles by -0.1 / +0.1 s (English track, else Persian) |
| B | Bookmark the current time |
| Ctrl+K | Command palette |

* Offsets are stored per video and track (`sub_offsets`, absolute values in 0.1 s steps, +-120 s) and applied when
  the cues are rendered, so the subtitle files are untouched. The CC menu has the same controls per track.
* A pencil on a transcript row edits that cue. `PUT /api/videos/{id}/subtitles/{lang}/cues/{index}` checks the text the
  user saw (`expected`, else 409), saves the track as `edited` and keeps the first version as `subs/<id>/<lang>.orig.vtt`.
* Bookmarks (`bookmarks`) are unique per 0.1 s slot, have an optional note, are listed in the panel and drawn on the
  seek bar.

## Player
* Seek-bar previews: `GET /api/videos/{id}/sprite` starts a single-flight ffmpeg job (keyframes only, at most 100
  tiles of 160x90, one at a time) and returns `pending` until `sprite.jpg` is cached under `<storage>/sprites/`. The
  watch page polls every 3 s (max 40 times, cancelled on leave). Failures are not retried for 10 minutes.
* Cinema mode (theater, key T): a throttled 8x8 canvas sample of the frame tints a glow around the player. It is off when
  `prefers-reduced-motion` is set or the "Ambient glow" option is cleared.
* Mini player: leaving the watch page while playing moves the video to a corner player (`miniplayer.ts`,
  `MiniPlayer.vue`); it keeps saving the position and expands back to the watch page.
* Continue watching: `videos.position_at` records the last progress time; `GET /api/continue` lists started,
  unfinished videos, newest first (`ContinueShelf.vue` on the library).
* Late responses never overwrite newer state: lookups, vocabulary search, palette search and per-video loads are
  aborted or sequence-checked.

## Blur, word status, exports, audio mode
* **Blur Persian** (key H held reveals, Shift+H or the CC menu toggles, stored per video in `localStorage`): overlay and transcript.
* **Word status**: `GET /api/videos/{id}/words` maps each English token to new / learning (saved word) / known. "I know this word" in
  the popover calls `POST /api/words/known` (table `known_words`, migration 5, lemma-lite in `domain/lemma.py`). Comprehension % = known
  tokens / all tokens of the English track (`/api/videos/{id}/comprehension`, `/api/library/comprehension`), cached in
  `video_comprehension` with a signature of the track and the known list. Shown on cards and the watch page; the library sorts by it.
* **Anki export**: `POST /api/exports/anki` (job `export_anki`, lane `media`, dedupe `export:anki`) builds `anki.apkg` with genanki: word, meaning,
  both sentences, an mp3 clip of the cue (+-0.3 s) and a jpg frame; without genanki a `anki.zip` (TSV + media) is written. Download with
  `GET /api/exports/link?kind=anki` which returns a single-use `/api/files/{token}` URL (10 min; the file is deleted after the download).
* **MP3 export**: `POST /api/videos/{id}/export/mp3` caches `<storage>/audio/<id>.mp3`; the link does not delete the cache.
* **Audio-only mode** (headphones button, remembered): the picture is hidden, playback continues, Media Session shows title, artwork and
  next/previous; the **sleep timer** stops after 15/30/60 minutes or at the end of the video.
* Every ffmpeg call goes through `adapters/ffrun.py` (timeout, killed on cancel). Paths come from the database, links are verified to be inside the storage root.

## Autoplay, watched state and library filters
* **Autoplay**: when a playlist video ends and "Autoplay" is on, a 5 s countdown overlay offers the next video. Esc, a click on the overlay or the
  Cancel button stops it, "Play now" skips the wait. The timer is a composable (`lib/countdown.ts`) that is cleared on cancel, on unmount and when the
  route changes, so it never navigates late. The end of a video also saves the position at the duration.
* **Watched**: `videos.watched_at`. `POST /api/videos/{id}/position` marks the video watched when the saved position *crosses* 90% of the duration
  (one atomic UPDATE; later saves keep the first stamp, and a manual "unwatched" is not undone by the player flushing the same position).
  `PUT /api/videos/{id}/watched {watched}` sets it by hand (absolute value, idempotent); the card menu and the watch-page menu use it. Cards show a check badge.
* **Library filters** (`lib/libraryFilter.ts`): status (all / unwatched / in progress / watched), under 20 minutes, has Persian subtitles, comprehension
  at least 50/70/90%, plus the existing search, category, tag and sort. The whole state is in the URL query (`?status=progress&short=1&fa=1&comp=70`),
  parsed defensively (unknown values mean "no filter") and replaced, not pushed, so typing does not fill the history. Filtering runs on the loaded
  list (the library page loads the newest 200 videos).

## Stats page
`/stats` (nav entry "Stats") shows `GET /api/stats` (`services/stats.py`, plain SQL aggregates):
* **Watch time per day** from `watch_days`, written by `Library.set_position`: the forward progress since the previously saved position is added
  to today's row inside the same transaction. Seeks (more than 30 s), backward moves and repeated or reordered saves add nothing, so retries cannot
  inflate the numbers; the player saves at most every 5 s of playback, which is the throttle. One row per (local day, video).
* **Words**: saved (total and last 30 days), known words, reviews from `review_log` (one row per *applied* answer, written in the review transaction),
  and the **review streak** (consecutive days with a review, counting from today, or from yesterday while today has none).
* **Top sources**: grouped by channel when known. yt-dlp's `channel` (else `uploader`) is stored in `videos.channel` (migration 6) at download time;
  videos without one (older downloads, local files) fall back to the host of the source URL, and local files form one "local" group.
* The chart (`BarChart.vue`, geometry in `lib/chart.ts`) is plain SVG with a described `role="img"`, bars hidden from assistive technology and the same
  numbers in a visually hidden table. In RTL the time axis is mirrored (newest day at the left).

## Subtitle and MKV export
* **SRT / VTT**: `GET /api/exports/link?kind=srt|vtt&video_id=&lang=&offset=true|false` writes the track to a random file under `<storage>/exports`
  (SRT with a BOM so Persian opens correctly in Windows players) and answers a single-use `/api/files/{token}` URL; the file is deleted after the
  download. `offset=true` applies the per-video sync offset of that track (`shift_cues`: clamped at 0, cues that end before 0 dropped).
  The watch page has SRT / VTT buttons per track and a remembered "apply the sync offset" checkbox.
* **MKV**: `POST /api/videos/{id}/export/mkv` (job `export_mkv`, lane `media`, dedupe key `export:mkv:<id>`, so a double click is one job). ffmpeg copies
  the video and audio streams (`-c copy`, no re-encode) and adds the Persian (`fas`, title "فارسی"; own translation first, else YouTube's) and English
  (`eng`) tracks as SRT soft subtitles with the sync offsets baked in. Progress comes from ffmpeg, cancel kills it, and the temporary `.part` file and
  work folder are removed on every path. Submitting needs a ready video and at least one track (422 otherwise). All write targets are checked to lie
  inside the storage root (`ExportFiles.inside`), and the link is served once and then removed. The file is built as `mkv-<id>.mkv`.
* Watch-page menu: "Download subtitles" (SRT/VTT per track) and "Export MKV with subtitles".
