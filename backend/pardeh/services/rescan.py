"""Rebuild or extend the library database from the files in the library folders (disaster recovery and "add a folder").

* Every folder is scanned for Pisheyar's own layout (`videos/<id>/`, `uploads/`, `subs/<id>/`).
* Scan folders (not the download folder) are also searched recursively for video files, which are indexed in place
  (absolute path, never moved or deleted by Pisheyar). Nested folders cannot be configured (services/folders.py), so no file is
  visited twice, and files already in the database are skipped, so a rescan is idempotent.
* A folder that is not available (unplugged drive) is skipped and reported; a scan only ever adds rows, so a missing
  folder can never remove library entries.
* One scan at a time (a second request gets 409). A scan works on the folder list it started with, so editing the list
  meanwhile cannot change a running scan.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from ..adapters import media
from ..domain.errors import Conflict, Unavailable
from ..domain.subtitles import parse_cues
from .folders import LibraryFolders
from .library import LANGS, VIDEO_EXTS, Library

_YT = re.compile(r"^[A-Za-z0-9_-]{11}$")
_scan_lock = threading.Lock()
MAX_DEPTH = 6
MAX_DIRS = 5000  # per folder: a mistakenly added drive root must not make a scan run for hours
_SKIP_DIRS = {"node_modules", "windows", "program files", "program files (x86)", "appdata", "exports", "audio", "sprites", "thumbs", "subs"}


def rescan(lib: Library, roots: list[Path] | None = None) -> dict[str, Any]:
    if not _scan_lock.acquire(blocking=False):
        raise Conflict("scan_running")
    try:
        skipped: list[dict[str, str]] = []
        if roots is None:
            roots, bad = LibraryFolders(lib.settings).scan_roots()
            skipped = [{"path": b.path, "error": b.error} for b in bad]
        stats: dict[str, Any] = {"videos": 0, "subtitles": 0, "skipped": 0, "unavailable": skipped, "truncated": False}
        try:
            download = lib.settings.storage_root()
        except Unavailable:
            download = None
        for root in roots:
            _scan_root(lib, root, download, stats)
        return stats
    finally:
        _scan_lock.release()


def _thumb(lib: Library, download: Path | None, src: Path, vid: int, at: float) -> None:
    if download is None:
        return
    thumb = download / "thumbs" / f"{vid}.jpg"
    if media.make_thumbnail(src, thumb, at):
        lib.set_thumb(vid, lib.rel(thumb))


def _walk_loose(root: Path, stats: dict[str, Any]):
    """Video files below `root`, depth- and size-bounded, skipping hidden and system folders."""
    stack, seen_dirs = [(root, 0)], 0
    while stack:
        d, depth = stack.pop()
        seen_dirs += 1
        if seen_dirs > MAX_DIRS:
            stats["truncated"] = True
            return
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name.lower())
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    n = e.name.lower()
                    if depth < MAX_DEPTH and not n.startswith((".", "$")) and n not in _SKIP_DIRS:
                        stack.append((Path(e.path), depth + 1))
                elif e.is_file() and Path(e.name).suffix.lower() in VIDEO_EXTS:
                    yield Path(e.path)
            except OSError:
                continue


def _scan_root(lib: Library, root: Path, download: Path | None, stats: dict[str, int]) -> None:
    new_ids: list[int] = []
    own_layout = download is None or root == download  # Pisheyar's own folders (videos/, uploads/) are owned only in the download folder

    def known(rel: str) -> bool:
        with lib.db.connect() as c:
            return c.execute("SELECT 1 FROM videos WHERE file_path=?", (rel,)).fetchone() is not None

    for d in sorted((root / "videos").glob("*")) if (root / "videos").is_dir() else []:
        vids = [p for p in sorted(d.iterdir()) if p.suffix.lower() in VIDEO_EXTS]
        if not d.is_dir() or not vids:
            continue
        f = vids[0]
        rel = lib.rel(f)
        yt = d.name if _YT.match(d.name) else None
        if known(rel) or (yt and lib.find_by_youtube_id(yt)):
            stats["skipped"] += 1
            continue
        info: dict[str, Any] = {}
        for j in d.glob("*.info.json"):
            try:
                info = json.loads(j.read_text("utf-8"))
            except (OSError, ValueError):
                pass
        title = info.get("title") or yt or f.stem
        dur = float(info.get("duration") or 0) or media.probe_duration(f)
        vid = lib.add_local_video(title, dur, rel, None, owned=own_layout)
        if yt:  # YouTube downloads keep their id and source url
            with lib.db.tx() as c:
                c.execute("UPDATE videos SET youtube_id=?, source_url=? WHERE id=?", (yt, f"https://www.youtube.com/watch?v={yt}", vid))
        thumb = next(iter(sorted(d.glob("*.jpg"))), None)
        if thumb is not None:
            lib.set_thumb(vid, lib.rel(thumb))
        else:
            _thumb(lib, download, f, vid, min(2.0, dur / 2))
        new_ids.append(vid)
        stats["videos"] += 1

    uploads = root / "uploads"
    for f in sorted(uploads.glob("*")) if uploads.is_dir() else []:
        if f.suffix.lower() in VIDEO_EXTS and not known(lib.rel(f)):
            vid = lib.add_local_video(f.stem, media.probe_duration(f), lib.rel(f), None, owned=own_layout)
            _thumb(lib, download, f, vid, 2.0)
            new_ids.append(vid)
            stats["videos"] += 1

    if download is None or root != download:  # a scan folder: also index loose video files in place
        for f in _walk_loose(root, stats):
            if known(lib.rel(f)):
                continue
            vid = lib.add_local_video(f.stem, media.probe_duration(f), lib.rel(f), None)
            _thumb(lib, download, f, vid, 2.0)
            new_ids.append(vid)
            stats["videos"] += 1

    # Subtitle folders are named after the old database id. Attach them directly when that id exists and has no tracks;
    # when ids were lost, map orphan folders to the recovered videos in order (only if the counts match).
    # Only the download folder is trusted for this: a scan folder's `subs/<n>` come from another install (other ids).
    subs_root = root / "subs"
    own_root = download is None or root == download
    dirs = sorted((p for p in subs_root.glob("*") if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name)) if own_root and subs_root.is_dir() else []
    with lib.db.connect() as c:
        existing = {r["id"] for r in c.execute("SELECT id FROM videos")}
        tracked = {r["video_id"] for r in c.execute("SELECT DISTINCT video_id FROM subtitles")}
    orphans = [d for d in dirs if int(d.name) not in tracked]
    direct = [d for d in orphans if int(d.name) in existing]
    lost = [d for d in orphans if int(d.name) not in existing]
    pairs = [(int(d.name), d) for d in direct]
    if lost and len(lost) == len([v for v in new_ids if v not in tracked and v not in {p[0] for p in pairs}]):
        pairs += list(zip([v for v in new_ids if v not in tracked and v not in {p[0] for p in pairs}], lost))
    for vid, d in pairs:
        for f in sorted(d.glob("*.vtt")):
            if f.stem not in LANGS:
                continue
            cues = parse_cues(f.read_text("utf-8", errors="replace"))
            if cues:
                lib.save_subtitle(vid, f.stem, "recovered", cues)
                stats["subtitles"] += 1
