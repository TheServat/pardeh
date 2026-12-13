"""URL and path validation shared by the API and the services."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .errors import Invalid

_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be"}
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def validate_http_url(url: str) -> str:
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or len(url) > 2048:
        raise Invalid("Only http(s) URLs are accepted")
    return url


def youtube_video_id(url: str) -> str | None:
    p = urlparse(url)
    if p.hostname not in _YT_HOSTS:
        return None
    if p.hostname.endswith("youtu.be"):
        cand = p.path.strip("/").split("/")[0]
    elif p.path == "/watch":
        cand = (parse_qs(p.query).get("v") or [""])[0]
    else:
        parts = [x for x in p.path.split("/") if x]
        cand = parts[1] if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live") else ""
    return cand if _YT_ID.match(cand) else None


def youtube_playlist_id(url: str) -> str | None:
    p = urlparse(url)
    if p.hostname not in _YT_HOSTS:
        return None
    pid = (parse_qs(p.query).get("list") or [""])[0]
    return pid if re.fullmatch(r"[A-Za-z0-9_-]{10,64}", pid) else None


def safe_join(root: Path, relative: str) -> Path:
    """Resolve `relative` under `root`, refusing anything that escapes it."""
    root = root.resolve()
    target = (root / relative).resolve()
    if target != root and root not in target.parents:
        raise Invalid("Path escapes the storage root")
    return target
