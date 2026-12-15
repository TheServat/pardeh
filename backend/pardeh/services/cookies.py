"""Browser cookie import (from the companion extension): validation, storage, pairing token."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

from ..config import AppConfig
from ..adapters.privatefile import write_private
from ..domain.errors import Invalid

MAX_BYTES = 1_000_000
ALLOWED_SUFFIXES = ("youtube.com", "google.com")
ALLOWED_ORIGIN_PREFIXES = ("chrome-extension://", "moz-extension://")
MAX_FAILURES = 10
WINDOW = 60.0
CODE_TTL = 120.0  # a pairing code lives two minutes and works once
MAX_CODES = 5  # codes outstanding at the same time (a double click must not fail, a flood must not grow memory)


def _digest(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


class CookieStore:
    def __init__(self, cfg: AppConfig) -> None:
        self.file = cfg.data_dir / "cookies.txt"
        self._token_file = cfg.data_dir / "pairing_token"
        self._link_file = cfg.data_dir / "extension_link.json"
        self._lock = threading.Lock()
        self._failures: list[float] = []
        self._codes: dict[str, float] = {}  # sha256(code) -> monotonic expiry; only hashes are kept in memory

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
            self._codes.clear()
            self._write_link({})  # the old pairing is void
            return tok

    # ---- automatic pairing (one-time code) -----------------------------
    def new_code(self) -> str:
        """Issue a short-lived one-time code. It travels only in the URL fragment of the pairing page, never to a server."""
        now = time.monotonic()
        with self._lock:
            self._codes = {h: exp for h, exp in self._codes.items() if exp > now}
            if len(self._codes) >= MAX_CODES:
                del self._codes[min(self._codes, key=self._codes.get)]  # drop the oldest
            code = secrets.token_urlsafe(24)
            self._codes[_digest(code)] = now + CODE_TTL
            return code

    def redeem(self, origin: str | None, code: str | None) -> str | None:
        """Exchange a valid one-time code for the long-lived token; None when refused. Single use (the pop is atomic)."""
        now = time.monotonic()
        with self._lock:
            self._failures = [t for t in self._failures if now - t < WINDOW]
            if len(self._failures) >= MAX_FAILURES:
                raise TooManyAttempts()
            exp = self._codes.pop(_digest(code), None) if code else None
            ok = bool(origin and origin.startswith(ALLOWED_ORIGIN_PREFIXES) and exp is not None and exp > now)
            if not ok:
                self._failures.append(now)
                return None
        self._touch("paired_at")
        return self.token()

    # ---- connection state (shown in Settings) --------------------------
    def link(self) -> dict:
        with self._lock:
            data = self._read_link()
        return {"connected": bool(data.get("paired_at")), "paired_at": data.get("paired_at"),
                "last_seen": data.get("last_seen"), "last_cookies_at": data.get("last_cookies_at")}

    def _touch(self, *keys: str) -> None:
        now = int(time.time())
        with self._lock:
            data = self._read_link()
            for k in keys:
                data[k] = now
            data.setdefault("paired_at", now)  # a manually pasted token counts as connected too
            self._write_link(data)

    def _read_link(self) -> dict:
        try:
            data = json.loads(self._link_file.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_link(self, data: dict) -> None:
        self._write(self._link_file, json.dumps(data))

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

    def save_from_extension(self, text: str) -> int:
        count = self.save(text)
        self._touch("last_seen", "last_cookies_at")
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
        write_private(path, text)  # 0600 from creation, atomic rename, Windows ACL


class TooManyAttempts(Exception):
    pass
