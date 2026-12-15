"""Can this computer reach the Pisheyar server? Shown by the header connection icon.

The addresses are the fixed product servers (brand.SERVERS: pisheyar.com behind Cloudflare, then the direct fallback), tried in
order; nothing from the client is ever fetched, so this is not an SSRF surface. One check runs at a time (single flight under a lock); callers in between get the cached answer, which lives
60 s after a success and 20 s after a failure, so a page full of polling tabs costs at most one request a minute.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from .. import brand
from .localmodels.fetch import tls_context

OK_TTL, FAIL_TTL = 60.0, 20.0
FORCE_GAP = 5.0  # "Retry now" re-checks at most every 5 s, so clicking repeatedly cannot turn into a request flood
TIMEOUT = httpx.Timeout(5.0)


@dataclass(frozen=True)
class Reachability:
    reachable: bool
    checked_at: float  # unix seconds
    via: str | None = None  # the server that answered first, or None


def _probe_site(url: str) -> bool:
    """Any HTTP answer below 500 means the site is up and reachable; redirects are not followed (no other host is touched)."""
    try:
        with httpx.Client(timeout=TIMEOUT, verify=tls_context(), follow_redirects=False,
                          headers={"User-Agent": f"{brand.NAME}-desktop"}) as client:
            return client.head(url).status_code < 500
    except httpx.HTTPError:
        return False


class SiteReachability:
    def __init__(self, urls: tuple[str, ...] = brand.SERVERS, probe: Callable[[str], bool] = _probe_site,
                 clock: Callable[[], float] = time.time) -> None:
        self._urls, self._probe, self._clock = urls, probe, clock
        self._lock = threading.Lock()
        self._last: Reachability | None = None

    def _fresh(self, now: float, force: bool) -> bool:
        last = self._last
        if last is None:
            return False
        return now - last.checked_at < (FORCE_GAP if force else OK_TTL if last.reachable else FAIL_TTL)

    def status(self, force: bool = False) -> Reachability:
        if self._fresh(self._clock(), force):
            return self._last  # type: ignore[return-value]
        with self._lock:  # single flight: whoever waited here reuses the answer the first caller just stored
            if self._fresh(self._clock(), force):
                return self._last  # type: ignore[return-value]
            via = next((u for u in self._urls if self._probe(u)), None)  # primary first, fallback only if it fails
            self._last = Reachability(via is not None, self._clock(), via)
            return self._last
