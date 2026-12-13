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


# Forward-only, idempotent migrations. Never drop or recreate user tables.
MIGRATIONS = [(1, _m1), (2, _m2_provider_column)]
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
                pending = [(v, fn) for v, fn in MIGRATIONS if v > current or "jobs" not in have]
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
