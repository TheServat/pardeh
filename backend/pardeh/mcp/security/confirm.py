"""Two-step confirmation and idempotency keys.

Destructive and costly capabilities never act on the first call unless the client confirms through MCP elicitation (its
own dialog). Otherwise the first call returns a confirm_token and a plain-language summary; repeating the call with the
token acts. The token is a random id bound to (client, capability, canonical arguments), valid for TTL seconds and
consumed on use, so it cannot be replayed, used for other arguments or used by another client.

Idempotency keys: a write that carries a key runs once per (client, capability, key); a repeat inside TTL returns the
stored result (and a repeat with different arguments is an error). Concurrent calls with the same key are
single-flighted by a per-key lock. Both stores are bounded.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from collections import OrderedDict
from typing import Any, Callable

from ...domain.errors import Conflict, Invalid

CONFIRM_TTL = 120.0
KEY_TTL = 600.0
MAX_ENTRIES = 500


def canonical(args: dict[str, Any]) -> str:
    """Stable digest of the arguments that define the action (control fields are not part of it)."""
    body = {k: v for k, v in args.items() if k not in ("confirm_token", "idempotency_key") and v is not None}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


class ConfirmStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._pending: OrderedDict[str, tuple[float, str, str, str]] = OrderedDict()

    def issue(self, client_id: str, capability: str, args: dict[str, Any]) -> tuple[str, int]:
        token = "cf_" + secrets.token_urlsafe(18)
        with self._lock:
            self._purge()
            self._pending[token] = (self._clock() + CONFIRM_TTL, client_id, capability, canonical(args))
            while len(self._pending) > MAX_ENTRIES:
                self._pending.popitem(last=False)
        return token, int(CONFIRM_TTL)

    def consume(self, token: str, client_id: str, capability: str, args: dict[str, Any]) -> None:
        with self._lock:
            self._purge()
            entry = self._pending.pop(token, None)  # single use, also when the check below fails
        if entry is None:
            raise Invalid("confirm_token_invalid: unknown, expired or already used; call the tool again to get a new one")
        _, cid, cap, digest = entry
        if (cid, cap, digest) != (client_id, capability, canonical(args)):
            raise Invalid("confirm_token_mismatch: the token belongs to a different action")

    def _purge(self) -> None:
        now = self._clock()
        for k in [k for k, v in self._pending.items() if v[0] < now]:
            del self._pending[k]


class IdempotencyStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._done: OrderedDict[tuple[str, str, str], tuple[float, str, Any]] = OrderedDict()
        self._flight: dict[tuple[str, str, str], threading.Lock] = {}

    def run(self, client_id: str, capability: str, key: str, args: dict[str, Any], action: Callable[[], Any]) -> tuple[Any, bool]:
        """(result, replayed). The action runs at most once per key while the key is remembered."""
        k = (client_id, capability, key)
        digest = canonical(args)
        with self._lock:
            lock = self._flight.setdefault(k, threading.Lock())
        try:
            with lock:
                with self._lock:
                    hit = self._done.get(k)
                    if hit and hit[0] < self._clock():
                        del self._done[k]
                        hit = None
                if hit:
                    if hit[1] != digest:
                        raise Conflict("idempotency_key_reused: this key was used for different arguments")
                    return hit[2], True
                result = action()
                with self._lock:
                    self._done[k] = (self._clock() + KEY_TTL, digest, result)
                    while len(self._done) > MAX_ENTRIES:
                        self._done.popitem(last=False)
                return result, False
        finally:
            with self._lock:
                if self._flight.get(k) is lock and not lock.locked():
                    self._flight.pop(k, None)
