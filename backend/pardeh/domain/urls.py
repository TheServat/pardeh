"""URL and path validation shared by the API and the services."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit

from .errors import Invalid

_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be"}
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
# Hosts the importer may fetch from. Everything else is refused before yt-dlp sees it (its generic extractor would
# otherwise fetch any URL: SSRF against localhost and the LAN).
IMPORT_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be",
                          "www.youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com"})
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")  # any external id that may reach a file name


def validate_yt_id(value: object) -> str:
    """An id that is safe as a single path component (no separators, dots or drive letters)."""
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise Invalid("Invalid video id")
    return value


def validate_import_url(url: str) -> str:
    """Strict check of a URL the user wants to import: http(s), YouTube hosts only, no credentials, no odd characters."""
    url = validate_http_url(url)
    if any(ord(c) < 33 or ord(c) == 127 or c == "\\" for c in url):
        raise Invalid("Only YouTube URLs can be imported")
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError as e:
        raise Invalid("Only YouTube URLs can be imported") from e
    if parts.username is not None or parts.password is not None or host not in IMPORT_HOSTS or port not in (None, 443, 80):
        raise Invalid("Only YouTube URLs can be imported")
    return url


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
