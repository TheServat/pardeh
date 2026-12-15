"""SQLite access. Plain SQL, one connection per operation (WAL, thread safe)."""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  duration REAL NOT NULL DEFAULT 0,
  source_url TEXT,
  youtube_id TEXT UNIQUE,
  file_path TEXT,              -- relative to the storage root
  thumb_path TEXT,             -- relative to the storage root
  status TEXT NOT NULL DEFAULT 'ready',   -- pending | ready
  position REAL NOT NULL DEFAULT 0,       -- resume position in seconds
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS tags (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS video_categories (
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
  PRIMARY KEY (video_id, category_id));
CREATE TABLE IF NOT EXISTS video_tags (
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
  PRIMARY KEY (video_id, tag_id));
CREATE TABLE IF NOT EXISTS playlists (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  source_url TEXT UNIQUE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS playlist_items (
  playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  position INTEGER NOT NULL,
  PRIMARY KEY (playlist_id, video_id));
CREATE TABLE IF NOT EXISTS subtitles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  lang TEXT NOT NULL,
  kind TEXT NOT NULL,          -- manual | youtube-auto | youtube-mt | generated | translated | edited | uploaded
  path TEXT NOT NULL,          -- relative to the storage root
  UNIQUE (video_id, lang));
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,          -- resolve | download | transcribe | translate
  lane TEXT NOT NULL,          -- net | gpu
  dedupe_key TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'queued',  -- queued | running | done | failed | cancelled
  progress REAL NOT NULL DEFAULT 0,
  message TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL DEFAULT '',
  attempts INTEGER NOT NULL DEFAULT 0,
  not_before REAL NOT NULL DEFAULT 0,     -- epoch seconds, used for retry backoff
  cancel_requested INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')));
-- Idempotency: at most one active job per dedupe key.
CREATE UNIQUE INDEX IF NOT EXISTS jobs_active_key ON jobs(dedupe_key) WHERE status IN ('queued','running');
CREATE TABLE IF NOT EXISTS tcache (key TEXT PRIMARY KEY, provider TEXT NOT NULL, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status);
"""


def _statements(script: str):
    buf = ""
    for line in script.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            yield buf
            buf = ""


def _m1(c: sqlite3.Connection) -> None:
    for st in _statements(SCHEMA):
        c.execute(st)


def _m2_provider_column(c: sqlite3.Connection) -> None:
    if "provider" not in {r["name"] for r in c.execute("PRAGMA table_info(subtitles)")}:
        c.execute("ALTER TABLE subtitles ADD COLUMN provider TEXT")


_LEARNING = """
CREATE TABLE IF NOT EXISTS word_cache (   -- meaning of one English word per translation provider
  word TEXT NOT NULL, provider TEXT NOT NULL, meaning TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (word, provider));
CREATE TABLE IF NOT EXISTS vocabulary (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  word TEXT NOT NULL COLLATE NOCASE,
  meaning TEXT NOT NULL DEFAULT '',
  sentence TEXT NOT NULL DEFAULT '',
  sentence_fa TEXT NOT NULL DEFAULT '',
  video_id INTEGER REFERENCES videos(id) ON DELETE SET NULL,
  at REAL NOT NULL DEFAULT 0,             -- seconds into the video
  ease REAL NOT NULL DEFAULT 2.5,         -- SM-2-lite state
  interval_days INTEGER NOT NULL DEFAULT 0,
  reps INTEGER NOT NULL DEFAULT 0,
  due_at INTEGER NOT NULL DEFAULT 0,      -- epoch seconds
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
-- Idempotency: saving the same word from the same sentence of the same video twice is a no-op.
CREATE UNIQUE INDEX IF NOT EXISTS vocabulary_unique ON vocabulary(word, COALESCE(video_id, 0), sentence);
CREATE INDEX IF NOT EXISTS vocabulary_due ON vocabulary(due_at);
CREATE TABLE IF NOT EXISTS bookmarks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  at_ms INTEGER NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (video_id, at_ms));
CREATE TABLE IF NOT EXISTS sub_offsets (   -- subtitle sync shift per video and track
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  lang TEXT NOT NULL, offset_ms INTEGER NOT NULL,
  PRIMARY KEY (video_id, lang));
"""


def _m4_learning(c: sqlite3.Connection) -> None:
    """Vocabulary, bookmarks, subtitle offsets, word cache and the time of the last resume position."""
    for st in _statements(_LEARNING):
        c.execute(st)
    if "position_at" not in {r["name"] for r in c.execute("PRAGMA table_info(videos)")}:
        c.execute("ALTER TABLE videos ADD COLUMN position_at INTEGER NOT NULL DEFAULT 0")


DISCOVER_SCHEMA = """
CREATE TABLE IF NOT EXISTS summaries (
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  lang TEXT NOT NULL,                  -- output language: fa | en
  length TEXT NOT NULL,                -- short | detailed
  provider TEXT NOT NULL,
  model TEXT NOT NULL DEFAULT '',
  transcript_hash TEXT NOT NULL,       -- sha256 of the transcript the summary was made from
  markdown TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (video_id, lang, length));
CREATE TABLE IF NOT EXISTS chapters (
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL,
  start REAL NOT NULL,
  title TEXT NOT NULL,
  source TEXT NOT NULL,                -- youtube | llm
  PRIMARY KEY (video_id, idx));
-- Search: one row per subtitle cue; `norm` is the length-preserving normalised text that FTS5 indexes.
CREATE TABLE IF NOT EXISTS cues (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  lang TEXT NOT NULL,
  start REAL NOT NULL,
  text TEXT NOT NULL,
  norm TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS cues_track ON cues(video_id, lang);
CREATE VIRTUAL TABLE IF NOT EXISTS cue_fts USING fts5(norm, content='cues', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS cues_ai AFTER INSERT ON cues BEGIN
  INSERT INTO cue_fts(rowid, norm) VALUES (new.id, new.norm);
END;
CREATE TRIGGER IF NOT EXISTS cues_ad AFTER DELETE ON cues BEGIN
  INSERT INTO cue_fts(cue_fts, rowid, norm) VALUES ('delete', old.id, old.norm);
END;
CREATE TABLE IF NOT EXISTS subscriptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  url TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'channel',          -- channel | playlist
  max_height INTEGER NOT NULL DEFAULT 720,
  auto_subs INTEGER NOT NULL DEFAULT 1,
  translate INTEGER NOT NULL DEFAULT 0,
  paused INTEGER NOT NULL DEFAULT 0,
  initial_backfill INTEGER NOT NULL DEFAULT 3,  -- newest videos fetched by the first check; older ones are only marked seen
  last_checked_at REAL,
  last_error TEXT NOT NULL DEFAULT '',
  fail_count INTEGER NOT NULL DEFAULT 0,
  next_check_at REAL NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
-- Videos already handled per subscription: a video the user deleted is never fetched again.
CREATE TABLE IF NOT EXISTS subscription_seen (
  subscription_id INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
  yt_id TEXT NOT NULL,
  PRIMARY KEY (subscription_id, yt_id));
"""


def _m3_discover(c: sqlite3.Connection) -> None:
    """Summaries, chapters, subtitle full-text search and subscriptions."""
    for st in _statements(DISCOVER_SCHEMA):
        c.execute(st)


_PROGRESS = """
CREATE TABLE IF NOT EXISTS known_words (lemma TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS video_comprehension (   -- cache: known/total English tokens, valid while `sig` matches
  video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
  known INTEGER NOT NULL, total INTEGER NOT NULL, sig TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS watch_days (            -- seconds actually watched per day and video (kept after a video is deleted)
  day TEXT NOT NULL, video_id INTEGER NOT NULL, seconds REAL NOT NULL DEFAULT 0, PRIMARY KEY (day, video_id));
CREATE TABLE IF NOT EXISTS review_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, word_id INTEGER, quality INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS review_log_at ON review_log(at);
"""


def _m5_progress(c: sqlite3.Connection) -> None:
    """Known words, comprehension cache, watched state, watch-time and review logs."""
    for st in _statements(_PROGRESS):
        c.execute(st)
    if "watched_at" not in {r["name"] for r in c.execute("PRAGMA table_info(videos)")}:
        c.execute("ALTER TABLE videos ADD COLUMN watched_at INTEGER")  # epoch seconds, NULL = not watched


def _m6_channel(c: sqlite3.Connection) -> None:
    """Channel (else uploader) name per video, filled from the yt-dlp info at download time."""
    if "channel" not in {r["name"] for r in c.execute("PRAGMA table_info(videos)")}:
        c.execute("ALTER TABLE videos ADD COLUMN channel TEXT")


_TRANSLATION = """
CREATE TABLE IF NOT EXISTS glossaries (            -- per-video translation glossary (terms JSON), cached per transcript hash
  video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
  transcript_hash TEXT NOT NULL, terms TEXT NOT NULL, edited INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS glossaries_hash ON glossaries(transcript_hash);
CREATE TABLE IF NOT EXISTS translation_info (      -- how a translated track was made: mode, model, tokens, cost, fallback sentences
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE, lang TEXT NOT NULL, info TEXT NOT NULL,
  PRIMARY KEY (video_id, lang));
"""


def _m7_translation(c: sqlite3.Connection) -> None:
    """Glossaries and translation track info (migration 6 belongs to a parallel branch)."""
    for st in _statements(_TRANSLATION):
        c.execute(st)


def _m8_hub(c: sqlite3.Connection) -> None:
    """Pisheyar Hub client: privacy flags per video, sync bookkeeping and change-capture triggers (adapters/hub_schema.py)."""
    from .hub_schema import migrate
    migrate(c)


def _m9_owned(c: sqlite3.Connection) -> None:
    """`owned`: the video file was created by Pisheyar (a download or an upload copy) and may be deleted with the video.
    An in-place import is never owned, even when it lies inside the download folder. Existing rows are owned when the
    file sits in `videos/<id>/` or `uploads/` (stored relative to the download folder)."""
    cols = {r["name"] for r in c.execute("PRAGMA table_info(videos)")}
    if "owned" in cols:
        return  # already migrated: never re-flag rows (a re-run must not undo a later decision)
    c.execute("ALTER TABLE videos ADD COLUMN owned INTEGER NOT NULL DEFAULT 0")
    if "file_path" in cols:  # (very old databases may lack it; their rows stay not owned, the safe default)
        c.execute("UPDATE videos SET owned=1 WHERE file_path IS NOT NULL AND (file_path LIKE 'videos/%' OR file_path LIKE 'videos\\%' "
                  "OR file_path LIKE 'uploads/%' OR file_path LIKE 'uploads\\%')")


# Forward-only, idempotent migrations. Never drop or recreate user tables.
MIGRATIONS = [(1, _m1), (2, _m2_provider_column), (3, _m3_discover),
              (4, _m4_learning),
              (5, _m5_progress), (6, _m6_channel),
              (7, _m7_translation), (8, _m8_hub), (9, _m9_owned)]
LATEST = MIGRATIONS[-1][0]


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._ready = False
        self.ensure_schema()

    def ensure_schema(self) -> None:
        """Create/upgrade the schema transactionally; back up an existing database before changing it."""
        with self._lock:
            conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                have = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                current = 0
                if "schema_version" in have:
                    current = conn.execute("SELECT COALESCE(MAX(version),0) v FROM schema_version").fetchone()["v"]
                elif "jobs" in have:
                    current = 1  # legacy database created before versioning
                applied = {r["version"] for r in conn.execute("SELECT version FROM schema_version")} if "schema_version" in have else set()
                pending = [(v, fn) for v, fn in MIGRATIONS if v not in applied or "jobs" not in have]  # by version, not by max: parallel branches add gaps
                if not pending and "schema_version" in have:
                    self._ready = True
                    return
                if "videos" in have and self.path.stat().st_size > 0:  # existing user data: keep a copy first
                    stamp = time.strftime("%Y%m%d-%H%M%S")
                    dst = sqlite3.connect(self.path.with_name(f"{self.path.name}.bak-{stamp}"))
                    conn.backup(dst)
                    dst.close()
                conn.execute("BEGIN IMMEDIATE")
                try:
                    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT (datetime('now')))")
                    conn.execute("CREATE TABLE IF NOT EXISTS tcache (key TEXT PRIMARY KEY, provider TEXT NOT NULL, text TEXT NOT NULL)")
                    for v, fn in MIGRATIONS:
                        fn(conn)
                        conn.execute("INSERT OR IGNORE INTO schema_version(version) VALUES(?)", (v,))
                    conn.execute("COMMIT")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
                self._ready = True
            finally:
                conn.close()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if not self._ready or not self.path.exists():
            self.ensure_schema()  # self-heals if the file was replaced while the app was running
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='jobs'").fetchone() is None:
                conn.close()
                self._ready = False
                self.ensure_schema()
                conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys=ON")
            yield conn
        finally:
            conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """One transaction per use case (BEGIN IMMEDIATE avoids writer upgrade deadlocks)."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
