"""Hybrid logical clock stamps, byte-for-byte the Hub's format: `%015d.%05d` = wall milliseconds, a dot, a counter.

Plain string comparison orders stamps; ties between devices are broken by device id (see `wins`).
"""
from __future__ import annotations

import re
import threading

PATTERN = re.compile(r"^\d{15}\.\d{5}$")
ZERO = format(0, "015d") + ".00000"
DAY_MS = 86_400_000


def valid(hlc: str) -> bool:
    return bool(PATTERN.match(hlc))


def make(wall_ms: int, counter: int = 0) -> str:
    return f"{wall_ms:015d}.{min(counter, 99999):05d}"


def wall_ms(hlc: str) -> int:
    return int(hlc[:15])


def wins(hlc: str, device: str, other_hlc: str, other_device: str) -> bool:
    """True when (hlc, device) is strictly newer than (other_hlc, other_device): last writer wins."""
    return (hlc, device) > (other_hlc, other_device)


class HlcClock:
    """One per device. `stamp` never goes backwards even if the system clock does; `observe` folds in stamps seen from the Hub."""

    def __init__(self, last: str = ZERO) -> None:
        self._last = last if valid(last) else ZERO
        self._lock = threading.Lock()

    @property
    def last(self) -> str:
        return self._last

    def stamp(self, now_ms: int) -> str:
        with self._lock:
            wall = wall_ms(self._last)
            self._last = make(now_ms) if wall < now_ms else make(wall, int(self._last[16:]) + 1)
            return self._last

    def observe(self, remote: str, now_ms: int) -> None:
        """Remember the newest stamp seen, but never a stamp more than a day ahead of this computer (a wrong clock elsewhere)."""
        if valid(remote) and wall_ms(remote) <= now_ms + DAY_MS:
            with self._lock:
                self._last = max(self._last, remote)
