"""Where exports live, safe file names and one-time download links."""
from __future__ import annotations

import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from ..domain.errors import Invalid, NotFound

LINK_TTL = 600.0       # a link must be used within ten minutes
STALE_AFTER = 86400.0  # leftovers of unfinished or undownloaded exports are swept after a day


def safe_name(text: str, fallback: str = "pardeh") -> str:
    """A file name part without separators, control characters or dots at the ends."""
    name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", " ", text).strip(" .")
    return re.sub(r"\s+", " ", name)[:80] or fallback


@dataclass
class _Link:
    path: Path
    filename: str
    delete_after: bool
    expires: float


class ExportFiles:
    """Exports are written under `<storage>/exports` (or `/audio` for cached MP3s) and served once through a random token."""

    def __init__(self, storage_root) -> None:
        self._root = storage_root          # callable returning the storage root (it can change in settings)
        self._links: dict[str, _Link] = {}
        self._lock = threading.Lock()

    def exports_dir(self) -> Path:
        d = self._root() / "exports"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def audio_dir(self) -> Path:
        d = self._root() / "audio"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def inside(self, path: Path) -> Path:
        """The resolved path, only when it lies strictly under the storage root (write targets are checked with this)."""
        root = self._root().resolve()
        real = path.resolve()
        if root not in real.parents:
            raise Invalid("Path is outside the storage folder")
        return real

    def sweep(self) -> None:
        """Remove old export leftovers (temporary folders and files nobody downloaded)."""
        cutoff = time.time() - STALE_AFTER
        for p in self.exports_dir().iterdir():
            try:
                if p.stat().st_mtime < cutoff:
                    if p.is_dir():
                        import shutil
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        p.unlink(missing_ok=True)
            except OSError:
                continue

    def issue(self, path: Path, filename: str, delete_after: bool) -> str:
        root = self._root().resolve()
        real = path.resolve()
        if root not in real.parents or not real.is_file():  # never serve anything outside the storage root
            raise NotFound("Export not ready")
        token = secrets.token_urlsafe(24)
        with self._lock:
            now = time.monotonic()
            self._links = {k: v for k, v in self._links.items() if v.expires > now}
            self._links[token] = _Link(real, safe_name(filename, "export"), delete_after, now + LINK_TTL)
        return token

    def take(self, token: str) -> _Link:
        """Single use: the token is gone after the first lookup."""
        with self._lock:
            link = self._links.pop(token, None)
        if link is None or link.expires < time.monotonic() or not link.path.is_file():
            raise NotFound("This link has expired or was already used")
        return link


def require_kind(kind: str) -> str:
    if kind not in ("anki", "mp3", "mkv", "srt", "vtt"):
        raise Invalid("Unknown export kind")
    return kind
