"""Audit log of MCP actions: one JSON line per call in `mcp/audit.jsonl`, shown in Settings.

Arguments are summarised, never copied: ids and short scalars are kept, long text (subtitle lines, notes) is reduced to a
length, so the log can neither leak third-party content nor grow without bound. The file rotates at MAX_BYTES (one
previous generation is kept). Writes are serialised by a lock and appended with a single write() call.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

MAX_BYTES = 512 * 1024
SHORT = 60


def summarize_args(args: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in args.items():
        if k in ("confirm_token", "idempotency_key") or v is None:
            continue
        if isinstance(v, (bool, int, float)):
            out[k] = v
        elif isinstance(v, str):
            out[k] = v if len(v) <= SHORT else f"<{len(v)} chars>"
        elif isinstance(v, (list, tuple, dict)):
            out[k] = f"<{len(v)} items>"
        else:
            out[k] = type(v).__name__
    return out


class AuditLog:
    def __init__(self, directory: Path, clock: Callable[[], float] = time.time) -> None:
        self.file = directory / "audit.jsonl"
        self._clock = clock
        self._lock = threading.Lock()

    def record(self, client: str, action: str, outcome: str, *, scope: str = "", effect: str = "", args: dict | None = None,
               detail: str = "") -> None:
        entry = {"at": int(self._clock()), "client": client, "action": action, "outcome": outcome, "scope": scope,
                 "effect": effect, "args": summarize_args(args or {}), "detail": detail[:200]}
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock:
            try:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                if self.file.exists() and self.file.stat().st_size > MAX_BYTES:
                    os.replace(self.file, self.file.with_suffix(".jsonl.1"))
                with self.file.open("a", encoding="utf-8", newline="") as f:
                    f.write(line)
            except OSError:
                pass  # an audit failure must never take a tool call down

    def recent(self, limit: int = 100) -> list[dict]:
        """Newest first. Reads only the tail of the current file (and the previous one when the current is short)."""
        limit = max(1, min(limit, 500))
        lines: deque[str] = deque(maxlen=limit)
        with self._lock:
            for f in (self.file.with_suffix(".jsonl.1"), self.file):
                try:
                    with f.open("r", encoding="utf-8") as fh:
                        lines.extend(fh)
                except OSError:
                    continue
        out = []
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except ValueError:
                continue
        return out
