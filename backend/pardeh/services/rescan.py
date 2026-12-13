"""Rebuild the library database from files already present in the storage root (disaster recovery)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..adapters import media
from ..domain.subtitles import parse_cues
from .library import LANGS, VIDEO_EXTS, Library

_YT = re.compile(r"^[A-Za-z0-9_-]{11}$")


def rescan(lib: Library) -> dict[str, int]:
    root = lib.settings.storage_root()
    stats = {"videos": 0, "subtitles": 0, "skipped": 0}
    new_ids: list[int] = []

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
        vid = lib.add_local_video(title, dur, rel, None)
        if yt:  # YouTube downloads keep their id and source url
            with lib.db.tx() as c:
                c.execute("UPDATE videos SET youtube_id=?, source_url=? WHERE id=?", (yt, f"https://www.youtube.com/watch?v={yt}", vid))
        thumb = next(iter(sorted(d.glob("*.jpg"))), None)
        if thumb is None:
            thumb = root / "thumbs" / f"{vid}.jpg"
            if not media.make_thumbnail(f, thumb, min(2.0, dur / 2)):
                thumb = None
        if thumb:
            lib.set_thumb(vid, lib.rel(thumb))
        new_ids.append(vid)
        stats["videos"] += 1

    uploads = root / "uploads"
    for f in sorted(uploads.glob("*")) if uploads.is_dir() else []:
        if f.suffix.lower() in VIDEO_EXTS and not known(lib.rel(f)):
            vid = lib.add_local_video(f.stem, media.probe_duration(f), lib.rel(f), None)
            thumb = root / "thumbs" / f"{vid}.jpg"
            if media.make_thumbnail(f, thumb, 2.0):
                lib.set_thumb(vid, lib.rel(thumb))
            new_ids.append(vid)
            stats["videos"] += 1

    # Subtitle folders are named after the old database id. Attach them directly when that id exists and has no tracks;
    # when ids were lost, map orphan folders to the recovered videos in order (only if the counts match).
    subs_root = root / "subs"
    dirs = sorted((p for p in subs_root.glob("*") if p.is_dir() and p.name.isdigit()), key=lambda p: int(p.name)) if subs_root.is_dir() else []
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
    return stats
