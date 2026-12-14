"""Library use cases: videos, categories, tags, playlists, subtitles (plain SQL)."""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path
from typing import Any

from ..adapters.db import Database
from ..domain.errors import Conflict, Invalid, NotFound
from ..domain.subtitles import Cue, parse_cues, to_srt, to_vtt
from .search import delete_cues, replace_cues
from .settings import SettingsStore

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"}
MAX_WATCH_STEP = 30.0  # larger forward jumps are seeks, not watching
WATCHED_FRACTION = 0.9  # a video counts as watched from 90% of its duration
LANGS = {"fa", "en", "fa-yt"}  # fa-yt: YouTube machine translation, kept apart from our own `fa`


def _norm_names(names: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for n in names:
        n = " ".join(n.split())
        if n:
            if len(n) > 80:
                raise Invalid("Name too long")
            seen.setdefault(n.lower(), n)
    return list(seen.values())


class Library:
    def __init__(self, db: Database, settings: SettingsStore) -> None:
        self.db = db
        self.settings = settings

    # ---- paths ---------------------------------------------------------
    def abs_path(self, stored: str | None) -> Path | None:
        """Stored paths are relative to the storage root, or absolute for in-place imports."""
        if not stored:
            return None
        p = Path(stored)
        return p if p.is_absolute() else self.settings.storage_root() / p

    def rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.settings.storage_root()).as_posix()

    # ---- videos --------------------------------------------------------
    def _decorate(self, conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        out = []
        for r in rows:
            v = dict(r)
            vid = v["id"]
            v["categories"] = [x["name"] for x in conn.execute(
                "SELECT c.name FROM categories c JOIN video_categories vc ON vc.category_id=c.id WHERE vc.video_id=? ORDER BY c.name", (vid,))]
            v["tags"] = [x["name"] for x in conn.execute(
                "SELECT t.name FROM tags t JOIN video_tags vt ON vt.tag_id=t.id WHERE vt.video_id=? ORDER BY t.name", (vid,))]
            v["subtitles"] = [dict(x) for x in conn.execute("SELECT lang, kind, provider FROM subtitles WHERE video_id=?", (vid,))]
            v["has_thumb"] = bool(v.pop("thumb_path"))
            v["playable"] = bool(v.pop("file_path")) and v["status"] == "ready"
            out.append(v)
        return out

    def list_videos(self, q: str = "", category: str = "", tag: str = "", playlist_id: int | None = None,
                    limit: int = 200, offset: int = 0) -> list[dict[str, Any]]:
        sql = "SELECT v.* FROM videos v"
        where, args = [], []
        if playlist_id is not None:
            sql += " JOIN playlist_items pi ON pi.video_id=v.id AND pi.playlist_id=?"
            args.append(playlist_id)
        if q:
            esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("(v.title LIKE ? ESCAPE '\\' OR v.source_url LIKE ? ESCAPE '\\')")
            args += [f"%{esc}%"] * 2
        if category:
            where.append("EXISTS (SELECT 1 FROM video_categories vc JOIN categories c ON c.id=vc.category_id WHERE vc.video_id=v.id AND c.name=?)")
            args.append(category)
        if tag:
            where.append("EXISTS (SELECT 1 FROM video_tags vt JOIN tags t ON t.id=vt.tag_id WHERE vt.video_id=v.id AND t.name=?)")
            args.append(tag)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY " + ("pi.position" if playlist_id is not None else "v.id DESC") + " LIMIT ? OFFSET ?"
        args += [min(max(limit, 1), 500), max(offset, 0)]
        with self.db.connect() as conn:
            return self._decorate(conn, conn.execute(sql, args).fetchall())

    def get_video(self, video_id: int) -> dict[str, Any]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchall()
            if not rows:
                raise NotFound("Video not found")
            return self._decorate(conn, rows)[0]

    def raw_video(self, video_id: int) -> sqlite3.Row:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
        if row is None:
            raise NotFound("Video not found")
        return row

    def find_by_youtube_id(self, yt_id: str) -> sqlite3.Row | None:
        with self.db.connect() as conn:
            return conn.execute("SELECT * FROM videos WHERE youtube_id=?", (yt_id,)).fetchone()

    def upsert_youtube_video(self, yt_id: str, title: str, duration: float, url: str) -> int:
        """Create (or fetch) the row for a YouTube id; the unique key makes this race-free."""
        with self.db.tx() as conn:
            conn.execute(
                "INSERT INTO videos(title,duration,source_url,youtube_id,status) VALUES(?,?,?,?,'pending') "
                "ON CONFLICT(youtube_id) DO UPDATE SET title=excluded.title, duration=excluded.duration WHERE videos.status='pending'",
                (title, duration, url, yt_id))
            return conn.execute("SELECT id FROM videos WHERE youtube_id=?", (yt_id,)).fetchone()["id"]

    def add_local_video(self, title: str, duration: float, file_path: str, thumb_path: str | None = None) -> int:
        with self.db.tx() as conn:
            cur = conn.execute("INSERT INTO videos(title,duration,file_path,thumb_path,status) VALUES(?,?,?,?,'ready')",
                               (title, duration, file_path, thumb_path))
            return int(cur.lastrowid)

    def mark_ready(self, video_id: int, file_path: str, thumb_path: str | None, title: str | None = None,
                   duration: float | None = None) -> None:
        with self.db.tx() as conn:
            conn.execute(
                "UPDATE videos SET file_path=?, thumb_path=COALESCE(?,thumb_path), status='ready', "
                "title=COALESCE(?,title), duration=COALESCE(?,duration) WHERE id=?",
                (file_path, thumb_path, title, duration, video_id))

    def set_thumb(self, video_id: int, thumb_path: str) -> None:
        with self.db.tx() as conn:
            conn.execute("UPDATE videos SET thumb_path=? WHERE id=?", (thumb_path, video_id))

    def update_video(self, video_id: int, title: str | None, categories: list[str] | None, tags: list[str] | None) -> dict[str, Any]:
        with self.db.tx() as conn:
            if conn.execute("SELECT 1 FROM videos WHERE id=?", (video_id,)).fetchone() is None:
                raise NotFound("Video not found")
            if title is not None:
                if not title.strip():
                    raise Invalid("Title cannot be empty")
                conn.execute("UPDATE videos SET title=? WHERE id=?", (title.strip()[:300], video_id))
            for names, table, link, col in ((categories, "categories", "video_categories", "category_id"),
                                            (tags, "tags", "video_tags", "tag_id")):
                if names is None:
                    continue
                conn.execute(f"DELETE FROM {link} WHERE video_id=?", (video_id,))
                for name in _norm_names(names):
                    conn.execute(f"INSERT OR IGNORE INTO {table}(name) VALUES(?)", (name,))
                    row = conn.execute(f"SELECT id FROM {table} WHERE name=?", (name,)).fetchone()
                    conn.execute(f"INSERT OR IGNORE INTO {link}(video_id,{col}) VALUES(?,?)", (video_id, row["id"]))
        return self.get_video(video_id)

    def set_position(self, video_id: int, position: float) -> None:
        """Save the resume position. Crossing 90% of the duration marks the video watched once; a manual
        "unwatched" therefore stays until playback crosses the line again (one atomic UPDATE, no read first)."""
        with self.db.tx() as conn:
            self._count_watch_time(conn, video_id, position)
            conn.execute(
                "UPDATE videos SET watched_at=CASE WHEN watched_at IS NULL AND duration>0 AND ?1>=duration*?2 AND position<duration*?2 "
                "THEN CAST(strftime('%s','now') AS INTEGER) ELSE watched_at END, "
                "position=?1, position_at=CAST(strftime('%s','now') AS INTEGER) WHERE id=?3",
                (max(0.0, position), WATCHED_FRACTION, video_id))

    def set_channel(self, video_id: int, channel: str) -> None:
        if channel.strip():
            with self.db.tx() as conn:
                conn.execute("UPDATE videos SET channel=? WHERE id=?", (channel.strip()[:120], video_id))

    @staticmethod
    def _count_watch_time(conn: sqlite3.Connection, video_id: int, position: float) -> None:
        """Add the forward progress since the last saved position to today's total. Seeks (more than
        MAX_WATCH_STEP seconds), backwards moves and repeated or reordered saves add nothing, so a retried
        request cannot inflate the numbers. Runs in the position transaction: one write per save."""
        row = conn.execute("SELECT position FROM videos WHERE id=?", (video_id,)).fetchone()
        if row is None:
            return
        delta = position - row["position"]
        if 0 < delta <= MAX_WATCH_STEP:
            conn.execute("INSERT INTO watch_days(day,video_id,seconds) VALUES(date('now','localtime'),?,?) "
                         "ON CONFLICT(day,video_id) DO UPDATE SET seconds=seconds+excluded.seconds", (video_id, delta))

    def set_watched(self, video_id: int, watched: bool) -> None:
        """Manual mark. An absolute value, so a retried or doubled request changes nothing more."""
        with self.db.tx() as conn:
            cur = conn.execute(
                "UPDATE videos SET watched_at=CASE WHEN ? THEN COALESCE(watched_at, CAST(strftime('%s','now') AS INTEGER)) ELSE NULL END WHERE id=?",
                (1 if watched else 0, video_id))
            if cur.rowcount == 0:
                raise NotFound("Video not found")

    def delete_video(self, video_id: int) -> None:
        row = self.raw_video(video_id)
        root = self.settings.storage_root()
        with self.db.tx() as conn:
            conn.execute("DELETE FROM videos WHERE id=?", (video_id,))
        # Only delete files we own (inside the storage root); in-place imports are never touched.
        for key in ("file_path", "thumb_path"):
            p = self.abs_path(row[key])
            if p and root in p.resolve().parents and p.exists():
                p.unlink(missing_ok=True)
        shutil.rmtree(root / "subs" / str(video_id), ignore_errors=True)

    def names(self, table: str) -> list[dict[str, Any]]:
        link, col = ("video_categories", "category_id") if table == "categories" else ("video_tags", "tag_id")
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute(
                f"SELECT t.name, COUNT(l.video_id) AS count FROM {table} t LEFT JOIN {link} l ON l.{col}=t.id GROUP BY t.id ORDER BY t.name")]

    # ---- playlists -----------------------------------------------------
    def create_playlist(self, name: str, source_url: str | None = None) -> int:
        name = name.strip()[:200]
        if not name:
            raise Invalid("Playlist name required")
        with self.db.tx() as conn:
            if source_url:
                row = conn.execute("SELECT id FROM playlists WHERE source_url=?", (source_url,)).fetchone()
                if row:
                    return row["id"]
            return int(conn.execute("INSERT INTO playlists(name,source_url) VALUES(?,?)", (name, source_url)).lastrowid)

    def set_playlist_items(self, playlist_id: int, video_ids: list[int]) -> None:
        """Replace the ordered content of a playlist atomically."""
        with self.db.tx() as conn:
            if conn.execute("SELECT 1 FROM playlists WHERE id=?", (playlist_id,)).fetchone() is None:
                raise NotFound("Playlist not found")
            conn.execute("DELETE FROM playlist_items WHERE playlist_id=?", (playlist_id,))
            for pos, vid in enumerate(dict.fromkeys(video_ids)):
                conn.execute("INSERT INTO playlist_items(playlist_id,video_id,position) VALUES(?,?,?)", (playlist_id, vid, pos))

    def add_to_playlist(self, playlist_id: int, video_id: int) -> None:
        with self.db.tx() as conn:
            pos = conn.execute("SELECT COALESCE(MAX(position)+1,0) p FROM playlist_items WHERE playlist_id=?", (playlist_id,)).fetchone()["p"]
            try:
                conn.execute("INSERT INTO playlist_items(playlist_id,video_id,position) VALUES(?,?,?)", (playlist_id, video_id, pos))
            except sqlite3.IntegrityError as e:
                if "FOREIGN" in str(e).upper():
                    raise NotFound("Playlist or video not found") from e
                raise Conflict("Already in playlist") from e

    def remove_from_playlist(self, playlist_id: int, video_id: int) -> None:
        with self.db.tx() as conn:
            conn.execute("DELETE FROM playlist_items WHERE playlist_id=? AND video_id=?", (playlist_id, video_id))

    def list_playlists(self) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT p.id, p.name, p.source_url, COUNT(pi.video_id) AS count FROM playlists p "
                "LEFT JOIN playlist_items pi ON pi.playlist_id=p.id GROUP BY p.id ORDER BY p.id DESC")]

    def get_playlist(self, playlist_id: int) -> dict[str, Any]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT id,name,source_url FROM playlists WHERE id=?", (playlist_id,)).fetchone()
        if row is None:
            raise NotFound("Playlist not found")
        return {**dict(row), "videos": self.list_videos(playlist_id=playlist_id, limit=500)}

    def rename_playlist(self, playlist_id: int, name: str) -> None:
        if not name.strip():
            raise Invalid("Playlist name required")
        with self.db.tx() as conn:
            conn.execute("UPDATE playlists SET name=? WHERE id=?", (name.strip()[:200], playlist_id))

    def delete_playlist(self, playlist_id: int) -> None:
        with self.db.tx() as conn:
            conn.execute("DELETE FROM playlists WHERE id=?", (playlist_id,))

    # ---- subtitles -----------------------------------------------------
    def subtitle_file(self, video_id: int, lang: str) -> Path:
        return self.settings.storage_root() / "subs" / str(video_id) / f"{lang}.vtt"

    def save_subtitle(self, video_id: int, lang: str, kind: str, cues: list[Cue], provider: str | None = None) -> None:
        if lang not in LANGS:
            raise Invalid("Unsupported subtitle language")
        self.raw_video(video_id)
        path = self.subtitle_file(video_id, lang)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(to_vtt(cues), "utf-8")
        tmp.replace(path)  # atomic: readers never see a half-written file
        with self.db.tx() as conn:
            conn.execute("INSERT INTO subtitles(video_id,lang,kind,path,provider) VALUES(?,?,?,?,?) "
                         "ON CONFLICT(video_id,lang) DO UPDATE SET kind=excluded.kind, path=excluded.path, provider=excluded.provider",
                         (video_id, lang, kind, self.rel(path), provider))
            replace_cues(conn, video_id, lang, cues)  # search index follows the track in the same transaction

    def subtitle_info(self, video_id: int, lang: str) -> sqlite3.Row | None:
        with self.db.connect() as conn:
            return conn.execute("SELECT * FROM subtitles WHERE video_id=? AND lang=?", (video_id, lang)).fetchone()

    def load_subtitle(self, video_id: int, lang: str) -> list[Cue]:
        if self.subtitle_info(video_id, lang) is None:
            raise NotFound("Subtitle not found")
        return parse_cues(self.subtitle_file(video_id, lang).read_text("utf-8"))

    def subtitle_text(self, video_id: int, lang: str, fmt: str) -> str:
        cues = self.load_subtitle(video_id, lang)
        return to_srt(cues) if fmt == "srt" else to_vtt(cues)

    def delete_subtitle(self, video_id: int, lang: str) -> None:
        self.subtitle_file(video_id, lang).unlink(missing_ok=True)
        with self.db.tx() as conn:
            conn.execute("DELETE FROM subtitles WHERE video_id=? AND lang=?", (video_id, lang))
            delete_cues(conn, video_id, lang)
