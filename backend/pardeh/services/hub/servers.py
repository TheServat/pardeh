"""Which Hub addresses the desktop talks to. Fixed product servers; a development override comes only from the environment."""
from __future__ import annotations

from urllib.parse import urlsplit

from ... import brand
from ...runtime import env

LOOPBACK = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}


def configured_servers() -> tuple[str, ...]:
    """brand.SERVERS in order (pisheyar.com, then the direct fallback). `OLY_HUB_URL` replaces them for development against a local
    Hub; it is read from the process environment only, never from the browser or any API, and plain http is accepted only for
    loopback hosts. A bad value is ignored (the product servers stay)."""
    override = env("HUB_URL").strip().rstrip("/")
    if override:
        parts = urlsplit(override)
        if parts.scheme == "https" or (parts.scheme == "http" and (parts.hostname or "") in LOOPBACK):
            if parts.hostname and not parts.username and not parts.query and not parts.fragment and parts.path in ("", "/"):
                return (override,)
    return brand.SERVERS


def hosts_of(servers: tuple[str, ...] | list[str]) -> set[str]:
    return {(urlsplit(s).hostname or "").lower() for s in servers}
