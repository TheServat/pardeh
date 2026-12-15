"""Library use cases: videos, categories, tags, playlists, subtitles (plain SQL)."""
from __future__ import annotations

import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from ..adapters.atomic import replace_atomic
from ..adapters.db import Database
from ..domain.errors import Conflict, Invalid, NotFound
from ..domain.subtitles import Cue, parse_cues, to_srt, to_vtt
from .search import delete_cues, replace_cues
from .settings import SettingsStore

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"}
MAX_WATCH_STEP = 30.0  # larger forward jumps are seeks, not watching
WATCHED_FRACTION = 0.9  # a video counts as watched from 90% of its duration
LANGS = {"fa", "en", "fa-yt"}  # fa-yt: YouTube machine translation, kept apart from our own `fa`


def is_network_path(raw: str | Path) -> bool:
    """UNC (`\\\\host\\share`, `//host/share`, `\\\\?\\UNC\\...`) and device (`\\\\.\\`) paths. Opening one makes Windows
    authenticate to that host (NTLM hash leak), and ffprobe/ffmpeg would do it for an agent-supplied path."""
    text = str(raw).strip()
    return text[:2] in ("\\\\", "//") or Path(text).drive[:2] in ("\\\\", "//")


def validate_import_path(raw: str) -> Path:
    """The rule for importing a local video in place: an absolute path without '..' to an existing file with a video extension.
    Shared by the REST route and the MCP tool, so both accept exactly the same paths."""
    if is_network_path(raw):
        raise Invalid("Network paths are not supported; copy the file to a local drive")
    p = Path(raw)
    if not p.is_absolute() or ".." in p.parts:
        raise Invalid("Use an absolute path without '..'")
    p = p.resolve(strict=False)
    if is_network_path(p):  # a mapped drive that resolves to a UNC path
        raise Invalid("Network paths are not supported; copy the file to a local drive")
    if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS:
        raise Invalid("Not a supported video file")
    return p


def create_unique(folder: Path, name: str) -> tuple[Path, Any]:
    """Create `folder/name` exclusively (O_EXCL) or, when taken, `stem-1.ext`, `stem-2.ext`... Returns the path and the open
    binary file. Two uploads or imports with the same name at once get different files: no check-then-create race."""
    folder.mkdir(parents=True, exist_ok=True)
    stem, ext = Path(name).stem, Path(name).suffix
    for n in range(0, 10_000):
        target = folder / (name if n == 0 else f"{stem}-{n}{ext}")
        try:
            return target, target.open("xb")
        except FileExistsError:
            continue
    raise Conflict("Too many files with this name")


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
        if p.is_absolute():
            return p
        # Relative = under a library folder. The download folder may have changed since it was stored, so look in every
        # folder (download folder first) and fall back to the download folder for a file that does not exist yet.
        roots = self.settings.library_roots()
        return next((r / p for r in roots if (r / p).exists()), roots[0] / p)

    def rel(self, path: Path) -> str:
        """Relative to the download folder when inside it, else the absolute path (files of scan folders stay in place).
        Judged against the folder in force now: an in-flight download that started in a folder which is no longer the
        download folder is stored absolute and still resolves."""
        resolved = path.resolve()
        try:
            return resolved.relative_to(self.settings.storage_root()).as_posix()
        except ValueError:
            return str(resolved)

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
            v["private"], v["no_sync"] = bool(v["private"]), bool(v["no_sync"])  # Hub privacy flags (see docs/hub.md)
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

    def has_source_url(self, url: str) -> bool:
        with self.db.connect() as conn:
            return conn.execute("SELECT 1 FROM videos WHERE source_url=? LIMIT 1", (url,)).fetchone() is not None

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

    def add_local_video(self, title: str, duration: float, file_path: str, thumb_path: str | None = None, owned: bool = False) -> int:
        """`owned`: Pisheyar created the file (upload copy, download), so deleting the video deletes it. In-place files never are."""
        with self.db.tx() as conn:
            cur = conn.execute("INSERT INTO videos(title,duration,file_path,thumb_path,status,owned) VALUES(?,?,?,?,'ready',?)",
                               (title, duration, file_path, thumb_path, 1 if owned else 0))
            return int(cur.lastrowid)

    def mark_ready(self, video_id: int, file_path: str, thumb_path: str | None, title: str | None = None,
                   duration: float | None = None) -> None:
        with self.db.tx() as conn:
            conn.execute(
                "UPDATE videos SET file_path=?, thumb_path=COALESCE(?,thumb_path), status='ready', "
                "title=COALESCE(?,title), duration=COALESCE(?,duration), owned=1 WHERE id=?",
                (file_path, thumb_path, title, duration, video_id))

    def set_thumb(self, video_id: int, thumb_path: str) -> None:
        with self.db.tx() as conn:
            conn.execute("UPDATE videos SET thumb_path=? WHERE id=?", (thumb_path, video_id))

    def update_video(self, video_id: int, title: str | None, categories: list[str] | None, tags: list[str] | None,
                     private: bool | None = None, no_sync: bool | None = None) -> dict[str, Any]:
        with self.db.tx() as conn:
            if conn.execute("SELECT 1 FROM videos WHERE id=?", (video_id,)).fetchone() is None:
                raise NotFound("Video not found")
            if title is not None:
                if not title.strip():
                    raise Invalid("Title cannot be empty")
                conn.execute("UPDATE videos SET title=? WHERE id=?", (title.strip()[:300], video_id))
            for column, flag in (("private", private), ("no_sync", no_sync)):  # absolute values: a retried request changes nothing more
                if flag is not None:
                    conn.execute(f"UPDATE videos SET {column}=? WHERE id=?", (1 if flag else 0, video_id))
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
        # Delete only what Pisheyar created: the video file when `owned` (never an in-place import, even one inside the download
        # folder), and the generated thumbnail; both only below the download folder (scan folders are never written).
        for key in ("file_path", "thumb_path"):
            if key == "file_path" and not row["owned"]:
                continue
            p = self.abs_path(row[key])
            if p and root in p.resolve().parents and p.exists():
                p.unlink(missing_ok=True)
        shutil.rmtree(root / "subs" / str(video_id), ignore_errors=True)  # download folder only; scan folders are never written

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
    def subtitle_write_path(self, video_id: int, lang: str) -> Path:
        """Where a track is written: always the download folder. Scan folders are read-only for Pisheyar, and a `subs/<id>`
        folder found in one of them belongs to whatever install produced it, not to this database's video ids."""
        return self.settings.storage_root() / "subs" / str(video_id) / f"{lang}.vtt"

    def subtitle_file(self, video_id: int, lang: str) -> Path:
        """Where a track is read from: the path this database recorded for it (it may still sit in a folder that is a
        scan folder now), else the download folder. Never guessed from another folder's `subs/<id>`."""
        row = self.subtitle_info(video_id, lang)
        if row is not None:
            recorded = self.abs_path(row["path"])
            if recorded is not None and recorded.exists():
                return recorded
        return self.subtitle_write_path(video_id, lang)

    def save_subtitle(self, video_id: int, lang: str, kind: str, cues: list[Cue], provider: str | None = None) -> None:
        if lang not in LANGS:
            raise Invalid("Unsupported subtitle language")
        self.raw_video(video_id)
        path = self.subtitle_write_path(video_id, lang)  # copy-on-write: a track read from a scan folder is saved here
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")  # unique: concurrent saves never share a temp file
        try:
            tmp.write_text(to_vtt(cues), "utf-8")
            replace_atomic(tmp, path)  # atomic; retried while a Windows reader holds the file open
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        with self.db.tx() as conn:
            conn.execute("INSERT INTO subtitles(video_id,lang,kind,path,provider) VALUES(?,?,?,?,?) "
                         "ON CONFLICT(video_id,lang) DO UPDATE SET kind=excluded.kind, path=excluded.path, provider=excluded.provider",
                         (video_id, lang, kind, self.rel(path), provider))
            replace_cues(conn, video_id, lang, cues)  # search index follows the track in the same transaction

    def put_cues(self, video_id: int, lang: str, cues: list[Cue]) -> None:
        """Store a track written by the user or a tool: validated, and marked `edited` when the track existed, else `uploaded`."""
        if lang not in LANGS:
            raise Invalid("Unsupported language")
        if not cues or any(c.end <= c.start for c in cues):
            raise Invalid("Cues must be non-empty with end after start")
        info = self.subtitle_info(video_id, lang)
        self.save_subtitle(video_id, lang, "edited" if info else "uploaded", cues)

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
        # Only the copy in the download folder is removed; a file in a scan folder is read-only for us. The database row
        # goes either way, so the track disappears from the library (a later rescan does not re-attach it by id).
        own = self.subtitle_write_path(video_id, lang)
        own.unlink(missing_ok=True)
        with self.db.tx() as conn:
            conn.execute("DELETE FROM subtitles WHERE video_id=? AND lang=?", (video_id, lang))
            delete_cues(conn, video_id, lang)
