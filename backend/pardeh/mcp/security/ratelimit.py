"""Per-client rate limits (token bucket, in memory). A runaway agent loop gets a clear `rate_limited` error with a retry hint
instead of hammering the engine; costly tools have their own, much smaller bucket."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable


@dataclass
class Bucket:
    capacity: float
    per_second: float
    tokens: float
    at: float


class RateLimited(Exception):
    def __init__(self, retry_after: float) -> None:
        super().__init__(f"rate_limited: retry in {retry_after:.0f}s")
        self.retry_after = retry_after


class RateLimiter:
    def __init__(self, calls_per_minute: int = 120, costly_per_minute: int = 12, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._spec = {"call": (calls_per_minute, calls_per_minute / 60.0), "costly": (costly_per_minute, costly_per_minute / 60.0)}
        self._buckets: dict[tuple[str, str], Bucket] = {}

    def take(self, client_id: str, costly: bool = False) -> None:
        """Consume one call from the client's bucket(s); raises RateLimited without consuming when empty."""
        kinds = ("call", "costly") if costly else ("call",)
        now = self._clock()
        with self._lock:
            buckets = []
            for k in kinds:
                cap, rate = self._spec[k]
                b = self._buckets.setdefault((client_id, k), Bucket(cap, rate, float(cap), now))
                b.tokens = min(b.capacity, b.tokens + (now - b.at) * b.per_second)
                b.at = now
                buckets.append(b)
            short = [b for b in buckets if b.tokens < 1]
            if short:
                raise RateLimited(max((1 - b.tokens) / b.per_second for b in short))
            for b in buckets:
                b.tokens -= 1

    def forget(self, client_id: str) -> None:
        with self._lock:
            for k in [k for k in self._buckets if k[0] == client_id]:
                del self._buckets[k]
