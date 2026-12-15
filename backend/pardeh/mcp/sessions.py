"""The live MCP sessions (one per connected client connection) as the engine sees them.

A session registers itself when its server task starts (the lowlevel server's per-session lifespan) and leaves when it
ends, so the registry never keeps a dead connection. The engine's own jobs use it to find a client whose model can be
sampled, and the agent provider uses it to know that someone is connected.
"""
from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .security.tokens import Client


@dataclass(eq=False)
class SessionState:
    loop: asyncio.AbstractEventLoop
    client: Client | None = None          # set by the first request that carries a token
    session: Any = None                   # mcp.server.session.ServerSession
    opened_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    sampling_lock: asyncio.Lock = field(default_factory=asyncio.Lock)  # one sampling request at a time per client

    def bind(self, session: Any, client: Client) -> None:
        self.session, self.client, self.last_seen = session, client, time.time()

    @property
    def client_name(self) -> str:
        info = getattr(getattr(self.session, "client_params", None), "clientInfo", None)
        return (getattr(info, "name", "") or (self.client.name if self.client else ""))[:60]

    @property
    def can_sample(self) -> bool:
        caps = getattr(getattr(self.session, "client_params", None), "capabilities", None)
        return bool(caps and getattr(caps, "sampling", None) is not None)

    @property
    def can_elicit(self) -> bool:
        caps = getattr(getattr(self.session, "client_params", None), "capabilities", None)
        return bool(caps and getattr(caps, "elicitation", None) is not None)


class SessionRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: list[SessionState] = []

    def add(self, state: SessionState) -> None:
        with self._lock:
            self._states.append(state)

    def remove(self, state: SessionState) -> None:
        with self._lock:
            self._states = [s for s in self._states if s is not state]

    def live(self, valid=lambda client: True) -> list[SessionState]:
        """Bound sessions whose client is still allowed (a revoked client disappears from here at once)."""
        with self._lock:
            return [s for s in self._states if s.client is not None and valid(s.client)]

    def sampling_candidates(self, valid=lambda client: True) -> list[SessionState]:
        return sorted((s for s in self.live(valid) if s.can_sample), key=lambda s: s.last_seen, reverse=True)

    def count(self) -> int:
        with self._lock:
            return len(self._states)

    def describe(self, valid=lambda client: True) -> list[dict[str, Any]]:
        return [{"client": s.client.name if s.client else "", "agent": s.client_name, "sampling": s.can_sample,
                 "since": int(s.opened_at), "last_seen": int(s.last_seen)} for s in self.live(valid)]
