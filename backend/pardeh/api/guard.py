"""Request-origin rules of the local API: exact Host and Origin allowlists plus a CSRF header.

A browser page of any other site (or a DNS-rebinding name that resolves to 127.0.0.1) must not be able to drive the
local API just because the request arrives from loopback:

* Host header: loopback names (and, with LAN access on, an IP literal or this machine's name) with *this server's port*.
* Origin header, when present: the Tauri webview origins, or the SPA served on this port. Anything else, including
  `null` and other localhost ports, is refused.
* State-changing methods need the `X-Oly-Client` header (a custom header cannot be sent cross-site without a CORS
  preflight, which this server never approves) or the desktop launch token header.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

from ..services.lan import is_loopback
from ..testmode import is_test_host

CSRF_HEADER = "x-oly-client"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "::1"})
TAURI_ORIGINS = frozenset({"tauri://localhost", "http://tauri.localhost", "https://tauri.localhost"})


def _split(netloc: str) -> tuple[str | None, int | None]:
    try:
        parts = urlsplit("//" + netloc)
        return (parts.hostname.lower() if parts.hostname else None), parts.port
    except ValueError:
        return None, None


def dev_origins_from_env() -> frozenset[str]:
    """Extra exact origins for development (the Vite dev server), e.g. OLY_DEV_ORIGINS=http://127.0.0.1:5173."""
    raw = os.environ.get("OLY_DEV_ORIGINS", "")
    return frozenset(o.strip().rstrip("/").lower() for o in raw.split(",") if o.strip())


@dataclass(frozen=True)
class OriginPolicy:
    port: int
    dev_origins: frozenset[str] = frozenset()

    def port_matches(self, host_header: str | None) -> bool:
        """The Host header names this server's own port (Host-name rules live in LanAccess.host_allowed)."""
        name, port = _split(host_header or "")
        return is_test_host(name) or port == self.port

    def origin_allowed(self, origin: str, host_header: str | None, lan_enabled: bool) -> bool:
        origin = origin.strip().rstrip("/").lower()
        if origin in TAURI_ORIGINS or origin in self.dev_origins:
            return True
        parts = urlsplit(origin)
        if parts.scheme != "http" or parts.path or parts.query or parts.username:
            return False
        try:
            name, port = parts.hostname, parts.port
        except ValueError:
            return False
        if is_test_host(name) or (name in LOOPBACK_NAMES and port == self.port):
            return True
        # LAN device: its page is served by this server, so Origin and Host name the same address.
        return bool(lan_enabled and host_header and parts.netloc == host_header.strip().lower())

    @staticmethod
    def csrf_ok(method: str, headers) -> bool:
        if method.upper() in SAFE_METHODS:
            return True
        return bool((headers.get(CSRF_HEADER) or "").strip() or (headers.get("x-pardeh-token") or "").strip())


def local_only(request: Request) -> None:
    """FastAPI dependency: only a client on this computer (loopback). A phone on the LAN may use the library but
    must never change settings, import files, install models or run the updater."""
    if not is_loopback(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail="local_only")


# The SPA, its API and its assets all come from this one origin: nothing else needs to be allowed. No inline scripts,
# no embeds, no framing (clickjacking), no plugins. Inline styles stay allowed because Vue sets element styles.
# connect-src also names the desktop shell's IPC endpoints (they exist only inside the Tauri webview) so the update and
# speech commands can use the fast custom protocol instead of the postMessage fallback.
SECURITY_HEADERS = {
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; connect-src 'self' ipc: http://ipc.localhost; "
                                "worker-src 'self'; manifest-src 'self'; object-src 'none'; base-uri 'none'; "
                                "form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
