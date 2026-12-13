"""Access from the local network (phone): off by default, protected by a random access token.

Design: the server binds 0.0.0.0 only when the `lan_access` setting was on at start. Requests from loopback are
always trusted (this is the user's own PC). Any other client must hold a session cookie derived from the token;
the cookie is obtained by POSTing the token to /api/lan/enter (the QR code carries it in the URL *fragment*, which
browsers never send, so it cannot reach an access log). The token is compared in constant time, can be rotated
(which invalidates every phone), and is never logged.
"""
from __future__ import annotations

import hmac
import ipaddress
import secrets
import socket
import threading
import time
from hashlib import sha256
from pathlib import Path

from ..config import AppConfig
from .settings import SettingsStore

COOKIE = "pardeh_lan"
LOOPBACK_NAMES = {"127.0.0.1", "::1", "localhost", "testclient"}
MAX_FAILURES = 10
WINDOW = 60.0
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "testserver"}


class TooManyAttempts(Exception):
    pass


def is_loopback(client_host: str | None) -> bool:
    if not client_host:
        return False
    if client_host in LOOPBACK_NAMES:
        return True
    try:
        ip = ipaddress.ip_address(client_host)
        return ip.is_loopback or bool(getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback)
    except ValueError:
        return False


def local_addresses() -> list[str]:
    """Private IPv4 addresses of this machine (best effort, no packets are sent)."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # UDP connect only selects the outgoing interface
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if ipaddress.ip_address(a).is_private and not a.startswith("127.")]


class LanAccess:
    def __init__(self, cfg: AppConfig, settings: SettingsStore) -> None:
        self.cfg, self.settings = cfg, settings
        self._file: Path = cfg.data_dir / "lan_token"
        self._lock = threading.Lock()
        self._failures: list[float] = []

    # ---- token -------------------------------------------------------------------
    def token(self) -> str:
        with self._lock:
            try:
                tok = self._file.read_text("utf-8").strip()
                if tok:
                    return tok
            except OSError:
                pass
            return self._new_token()

    def rotate(self) -> str:
        with self._lock:
            return self._new_token()

    def _new_token(self) -> str:
        tok = secrets.token_urlsafe(32)
        self._file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp")
        tmp.write_text(tok, "utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        tmp.replace(self._file)
        return tok

    def session_value(self) -> str:
        """Cookie value: derived from the token, so the raw token is never stored in the browser; rotating kills it."""
        return hmac.new(self.token().encode(), b"pardeh-lan-session", sha256).hexdigest()

    def exchange(self, token: str) -> str | None:
        """Constant-time check of the pasted token; returns the session cookie value or None. Throttled."""
        now = time.monotonic()
        with self._lock:
            self._failures = [t for t in self._failures if now - t < WINDOW]
            if len(self._failures) >= MAX_FAILURES:
                raise TooManyAttempts()
        if token and hmac.compare_digest(token.encode(), self.token().encode()):
            return self.session_value()
        with self._lock:
            self._failures.append(now)
        return None

    # ---- request gate ------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self.settings.get().lan_access

    @property
    def listening(self) -> bool:
        return self.cfg.host not in ("127.0.0.1", "localhost", "::1")

    def host_allowed(self, hostname: str | None, client: str | None) -> bool:
        """Host-header check (DNS-rebinding protection). LAN clients may use an IP literal or this machine's name."""
        if hostname in LOCAL_HOSTS:
            return True
        if is_loopback(client) or not self.enabled or not hostname:
            return False
        try:
            ipaddress.ip_address(hostname)
            return True
        except ValueError:
            me = socket.gethostname().lower()
            return hostname.lower() in (me, f"{me}.local")

    def deny(self, method: str, path: str, client: str | None, cookie: str | None) -> tuple[int, str] | None:
        """None = allowed; otherwise (status, detail). Loopback is always allowed."""
        if is_loopback(client):
            return None
        if not self.enabled:
            return 403, "lan_disabled"
        if not path.startswith("/api/") or (method == "POST" and path == "/api/lan/enter"):
            return None  # the app shell holds no data; entering needs no cookie yet
        if cookie and hmac.compare_digest(cookie.encode(), self.session_value().encode()):
            return None
        return 401, "lan_token_required"

    def origin_allowed(self, origin_host: str | None, host: str | None) -> bool:
        return origin_host in LOCAL_HOSTS or (self.enabled and origin_host is not None and origin_host == host)

    # ---- UI data -----------------------------------------------------------------
    def info(self) -> dict:
        addrs = local_addresses()
        link = f"http://{addrs[0]}:{self.cfg.port}/#lan={self.token()}" if addrs else None
        return {"enabled": self.enabled, "listening": self.listening, "port": self.cfg.port, "addresses": addrs, "link": link}
