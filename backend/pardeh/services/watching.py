"""Per-video viewing data: bookmarks, subtitle sync offsets and the continue-watching list."""
from __future__ import annotations

import sqlite3
from typing import Any

from ..adapters.db import Database
from ..domain.errors import Invalid, NotFound
from .library import LANGS, Library

MAX_OFFSET_SECONDS = 120.0
MAX_BOOKMARKS = 1000
MAX_NOTE = 500


def _must_exist(c: sqlite3.Connection, video_id: int) -> None:
    if c.execute("SELECT 1 FROM videos WHERE id=?", (video_id,)).fetchone() is None:
        raise NotFound("Video not found")


class Watching:
    def __init__(self, db: Database, lib: Library) -> None:
        self.db, self.lib = db, lib

    # ---- bookmarks -----------------------------------------------------
    def add_bookmark(self, video_id: int, at: float, note: str) -> dict[str, Any]:
        """Idempotent per 0.1 s slot: pressing the key twice keeps one bookmark (a non-empty note replaces the old one)."""
        at_ms = round(max(0.0, at) * 10) * 100
        with self.db.tx() as c:
            _must_exist(c, video_id)
            if c.execute("SELECT COUNT(*) n FROM bookmarks WHERE video_id=?", (video_id,)).fetchone()["n"] >= MAX_BOOKMARKS:
                raise Invalid("Too many bookmarks")
            c.execute("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,?,?) ON CONFLICT(video_id,at_ms) DO UPDATE SET "
                      "note=CASE WHEN excluded.note<>'' THEN excluded.note ELSE note END", (video_id, at_ms, note.strip()[:MAX_NOTE]))
            return dict(c.execute("SELECT id, video_id, at_ms, note FROM bookmarks WHERE video_id=? AND at_ms=?", (video_id, at_ms)).fetchone())

    def bookmarks(self, video_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as c:
            _must_exist(c, video_id)
            return [dict(r) for r in c.execute("SELECT id, video_id, at_ms, note FROM bookmarks WHERE video_id=? ORDER BY at_ms", (video_id,))]

    def set_note(self, video_id: int, bookmark_id: int, note: str) -> dict[str, Any]:
        with self.db.tx() as c:
            c.execute("UPDATE bookmarks SET note=? WHERE id=? AND video_id=?", (note.strip()[:MAX_NOTE], bookmark_id, video_id))
            row = c.execute("SELECT id, video_id, at_ms, note FROM bookmarks WHERE id=? AND video_id=?", (bookmark_id, video_id)).fetchone()
        if row is None:
            raise NotFound("Bookmark not found")
        return dict(row)

    def delete_bookmark(self, video_id: int, bookmark_id: int) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM bookmarks WHERE id=? AND video_id=?", (bookmark_id, video_id))

    # ---- subtitle sync offsets ----------------------------------------
    def offsets(self, video_id: int) -> dict[str, float]:
        with self.db.connect() as c:
            _must_exist(c, video_id)
            return {r["lang"]: r["offset_ms"] / 1000 for r in c.execute("SELECT lang, offset_ms FROM sub_offsets WHERE video_id=?", (video_id,))}

    def set_offset(self, video_id: int, lang: str, seconds: float) -> dict[str, float]:
        """Absolute value (not a delta) so a retried request is harmless; stored in 0.1 s steps."""
        if lang not in LANGS:
            raise Invalid("Unsupported language")
        if abs(seconds) > MAX_OFFSET_SECONDS:
            raise Invalid("Offset out of range")
        ms = round(seconds * 10) * 100
        with self.db.tx() as c:
            _must_exist(c, video_id)
            if ms == 0:
                c.execute("DELETE FROM sub_offsets WHERE video_id=? AND lang=?", (video_id, lang))
            else:
                c.execute("INSERT INTO sub_offsets(video_id,lang,offset_ms) VALUES(?,?,?) "
                          "ON CONFLICT(video_id,lang) DO UPDATE SET offset_ms=excluded.offset_ms", (video_id, lang, ms))
        return self.offsets(video_id)

    # ---- continue watching --------------------------------------------
    def continue_watching(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.db.connect() as c:
            ids = [r["id"] for r in c.execute(
                "SELECT id FROM videos WHERE status='ready' AND file_path IS NOT NULL AND position>5 "
                "AND (duration<=0 OR position<duration-10) ORDER BY position_at DESC, id DESC LIMIT ?", (min(max(limit, 1), 50),))]
        out = []
        for vid in ids:
            try:
                out.append(self.lib.get_video(vid))
            except NotFound:  # deleted between the two reads
                continue
        return out
