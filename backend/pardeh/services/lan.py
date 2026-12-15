"""Access from the local network (phone): off by default, protected by a random access token.

Design: when the `lan_access` setting is on at start, the engine opens a second listener on 0.0.0.0 with a stable port (the
`lan_port` setting; another free port when that one is taken, see netbind.py). The loopback listener keeps its private port.
Requests from loopback are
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
from urllib.parse import urlsplit

from ..adapters.privatefile import write_private
from ..config import AppConfig
from ..testmode import is_test_client, is_test_host
from .settings import SettingsStore

COOKIE = "pardeh_lan"
LOOPBACK_NAMES = {"127.0.0.1", "::1", "localhost"}
MAX_FAILURES = 10
WINDOW = 60.0
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
PHONE_RECENT_S = 120.0  # a phone counts as "connected" this long after its last authenticated request


class TooManyAttempts(Exception):
    pass


def is_loopback(client_host: str | None) -> bool:
    if not client_host:
        return False
    if client_host in LOOPBACK_NAMES or is_test_client(client_host):
        return True
    try:
        ip = ipaddress.ip_address(client_host)
        return ip.is_loopback or bool(getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback)
    except ValueError:
        return False


def is_loopback_host(host: str) -> bool:
    return host in LOOPBACK_NAMES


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
        self._lan_port: int | None = None  # the port the LAN listener actually got (None: not listening)
        self._bind_error = ""
        self._phone: tuple[str, float] | None = None  # (address, monotonic time) of the last authenticated phone request

    def set_listener(self, port: int | None, error: str = "") -> None:
        """Called once by main after the sockets are bound: which port the LAN listener got, or why it could not open."""
        self._lan_port, self._bind_error = port, error

    def serves_port(self, host_header: str | None) -> bool:
        """The Host header names the LAN listener's port."""
        if self._lan_port is None or not host_header:
            return False
        try:
            return urlsplit("//" + host_header).port == self._lan_port
        except ValueError:
            return False

    def note_phone(self, client: str | None) -> None:
        if client and not is_loopback(client):
            with self._lock:
                self._phone = (client, time.monotonic())

    def phone(self) -> dict | None:
        with self._lock:
            seen = self._phone
        if seen is None:
            return None
        age = time.monotonic() - seen[1]
        return {"address": seen[0], "seconds_ago": int(age), "recent": age < PHONE_RECENT_S}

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
        write_private(self._file, tok)  # 0600 from creation, atomic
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
        return self._lan_port is not None or not is_loopback_host(self.cfg.host)

    @property
    def port(self) -> int:
        """The port a phone must use: the LAN listener's, else the one the engine itself was given."""
        return self._lan_port if self._lan_port is not None else self.cfg.port

    @property
    def preferred_port(self) -> int:
        return self.settings.get().lan_port

    def host_allowed(self, hostname: str | None, client: str | None) -> bool:
        """Host-header check (DNS-rebinding protection). LAN clients may use an IP literal or this machine's name."""
        if hostname in LOCAL_HOSTS or is_test_host(hostname):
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
            self.note_phone(client)  # the "phone connected" indicator on the desktop
            return None
        return 401, "lan_token_required"

    def origin_allowed(self, origin_host: str | None, host: str | None) -> bool:
        return origin_host in LOCAL_HOSTS or is_test_host(origin_host) or (self.enabled and origin_host is not None and origin_host == host)

    # ---- UI data -----------------------------------------------------------------
    def info(self) -> dict:
        addrs = local_addresses()
        # Not listening yet (the setting was just turned on): the link already shows the port the next start will try first.
        port = self.port if self.listening else self.preferred_port
        link = f"http://{addrs[0]}:{port}/#lan={self.token()}" if addrs else None
        return {"enabled": self.enabled, "listening": self.listening, "port": port, "preferred_port": self.preferred_port,
                "port_changed": self.listening and self._lan_port is not None and self._lan_port != self.preferred_port,
                "bind_error": self._bind_error, "addresses": addrs, "link": link, "phone": self.phone()}
