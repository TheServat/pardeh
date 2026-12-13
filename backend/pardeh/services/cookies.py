"""Browser cookie import (from the companion extension): validation, storage, pairing token."""
from __future__ import annotations

import hmac
import os
import secrets
import threading
import time
from pathlib import Path

from ..config import AppConfig
from ..domain.errors import Invalid

MAX_BYTES = 1_000_000
ALLOWED_SUFFIXES = ("youtube.com", "google.com")
ALLOWED_ORIGIN_PREFIXES = ("chrome-extension://", "moz-extension://")
MAX_FAILURES = 10
WINDOW = 60.0


class CookieStore:
    def __init__(self, cfg: AppConfig) -> None:
        self.file = cfg.data_dir / "cookies.txt"
        self._token_file = cfg.data_dir / "pairing_token"
        self._lock = threading.Lock()
        self._failures: list[float] = []

    # ---- pairing -------------------------------------------------------
    def token(self) -> str:
        with self._lock:
            try:
                return self._token_file.read_text("utf-8").strip()
            except OSError:
                tok = secrets.token_urlsafe(24)
                self._write(self._token_file, tok)
                return tok

    def rotate_token(self) -> str:
        with self._lock:
            tok = secrets.token_urlsafe(24)
            self._write(self._token_file, tok)
            return tok

    def authorize(self, origin: str | None, token: str | None) -> bool:
        """Extension origin + constant-time token check, with failure throttling."""
        now = time.monotonic()
        with self._lock:
            self._failures = [t for t in self._failures if now - t < WINDOW]
            if len(self._failures) >= MAX_FAILURES:
                raise TooManyAttempts()
        ok = bool(origin and origin.startswith(ALLOWED_ORIGIN_PREFIXES) and token
                  and hmac.compare_digest(token.encode(), self.token().encode()))
        if not ok:
            with self._lock:
                self._failures.append(now)
        return ok

    # ---- cookies -------------------------------------------------------
    @staticmethod
    def sanitize(text: str) -> tuple[str, int]:
        """Keep only well-formed Netscape lines for youtube.com / google.com domains."""
        out = ["# Netscape HTTP Cookie File"]
        count = 0
        for line in text.replace("\r\n", "\n").split("\n"):
            raw = line[len("#HttpOnly_"):] if line.startswith("#HttpOnly_") else line
            if not raw.strip() or (raw.startswith("#") and raw is line):
                continue
            f = raw.split("\t")
            if len(f) != 7:
                raise Invalid("Not a Netscape cookie file (expected 7 tab-separated fields per line)")
            domain, flag, path, secure, expiry, name, _value = f
            if flag not in ("TRUE", "FALSE") or secure not in ("TRUE", "FALSE") or not expiry.isdigit() or not name or not path.startswith("/"):
                raise Invalid("Malformed cookie line")
            host = domain.lstrip(".").lower()
            if not any(host == s or host.endswith("." + s) for s in ALLOWED_SUFFIXES):
                continue  # silently drop everything outside YouTube/Google
            if any(c in line for c in "\x00\r"):
                raise Invalid("Malformed cookie line")
            out.append(line)
            count += 1
        if count == 0:
            raise Invalid("No YouTube/Google cookies found")
        return "\n".join(out) + "\n", count

    def save(self, text: str) -> int:
        if len(text.encode()) > MAX_BYTES:
            raise Invalid("Cookie file too large")
        clean, count = self.sanitize(text)
        with self._lock:
            self._write(self.file, clean)
        return count

    def status(self) -> dict:
        try:
            st = self.file.stat()
        except OSError:
            return {"present": False, "count": 0, "updated_at": None}
        n = sum(1 for l in self.file.read_text("utf-8").split("\n") if l and not l.startswith("# "))
        return {"present": True, "count": n, "updated_at": int(st.st_mtime)}

    def delete(self) -> None:
        with self._lock:
            self.file.unlink(missing_ok=True)

    def path_if_present(self) -> str:
        return str(self.file) if self.file.is_file() else ""

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # owner-only permissions
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


class TooManyAttempts(Exception):
    pass
