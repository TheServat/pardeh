"""Per-client access tokens.

A token is `oly_<id>_<secret>`. Only the SHA-256 of the whole token is stored (`mcp/tokens.json`, mode 0600, atomic
writes), so the file cannot be used to connect. The plain token is shown once when it is created. For stdio clients a
copy is also written to `mcp/clients/<name>.token` (0600) so the launcher can read it without the token ever appearing in
an argument list or a configuration file; revoking the client removes that file.

Lookups are constant-time on the secret, a revoked token stops working on the very next request, and `last_used` is
kept in memory and flushed at most every FLUSH_SECONDS so authentication never writes to disk per call.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ...adapters.privatefile import write_private
from ...domain.errors import Conflict, Invalid, NotFound
from ..registry import GRANTABLE_SCOPES, Scope

FLUSH_SECONDS = 30.0
MAX_CLIENTS = 20
PREFIX = "oly"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}$")


@dataclass(frozen=True)
class Client:
    """The authenticated caller of one request."""
    id: str
    name: str
    scopes: frozenset[Scope]

    def allows(self, scope: Scope) -> bool:
        return scope is Scope.READ or scope in self.scopes


@dataclass
class _Record:
    id: str
    name: str
    scopes: list[str]
    digest: str
    created_at: float
    last_used_at: float | None = None

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "scopes": ["read", *self.scopes], "created_at": int(self.created_at),
                "last_used_at": int(self.last_used_at) if self.last_used_at else None}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "client"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class TokenStore:
    def __init__(self, directory: Path, clock: Callable[[], float] = time.time) -> None:
        self.dir = directory
        self.file = directory / "tokens.json"
        self.clients_dir = directory / "clients"
        self._clock = clock
        self._lock = threading.RLock()
        self._records: dict[str, _Record] = {}
        self._dirty_at: float | None = None
        self._flushed = 0.0
        self._load()

    # ---- persistence -------------------------------------------------------
    def _load(self) -> None:
        try:
            raw = json.loads(self.file.read_text("utf-8"))
            self._records = {r["id"]: _Record(**r) for r in raw.get("clients", [])}
        except (OSError, ValueError, TypeError, KeyError):
            self._records = {}

    def _save(self) -> None:
        write_private(self.file, json.dumps({"clients": [r.__dict__ for r in self._records.values()]}, indent=2))
        self._dirty_at = None
        self._flushed = self._clock()

    def flush(self) -> None:
        with self._lock:
            if self._dirty_at is not None:
                self._save()

    # ---- management --------------------------------------------------------
    def create(self, name: str, scopes: list[str]) -> tuple[dict, str]:
        """Returns (public record, plain token). The token cannot be shown again."""
        name = " ".join(name.split())
        if not _NAME.match(name):
            raise Invalid("Client name: 1-40 letters, digits, space, dot, dash or underscore")
        try:
            granted = sorted({Scope(s) for s in scopes if s != "read"}, key=lambda s: list(GRANTABLE_SCOPES).index(s))
        except ValueError as e:
            raise Invalid("Unknown scope") from e
        with self._lock:
            if len(self._records) >= MAX_CLIENTS:
                raise Conflict("Too many clients; revoke one first")
            if any(r.name.lower() == name.lower() or slug(r.name) == slug(name) for r in self._records.values()):
                raise Conflict("A client with this name already exists")
            cid = secrets.token_hex(4)
            token = f"{PREFIX}_{cid}_{secrets.token_urlsafe(32)}"
            rec = _Record(cid, name, [s.value for s in granted], _digest(token), self._clock())
            self._records[cid] = rec
            self._save()
            write_private(self.clients_dir / f"{slug(name)}.token", token)
        return rec.public(), token

    def revoke(self, client_id: str) -> None:
        with self._lock:
            rec = self._records.pop(client_id, None)
            if rec is None:
                raise NotFound("Client not found")
            self._save()
            (self.clients_dir / f"{slug(rec.name)}.token").unlink(missing_ok=True)

    def list(self) -> list[dict]:
        with self._lock:
            return [r.public() for r in sorted(self._records.values(), key=lambda r: r.created_at)]

    def set_scopes(self, client_id: str, scopes: list[str]) -> dict:
        with self._lock:
            rec = self._records.get(client_id)
            if rec is None:
                raise NotFound("Client not found")
            try:
                rec.scopes = [s.value for s in sorted({Scope(s) for s in scopes if s != "read"}, key=lambda s: list(GRANTABLE_SCOPES).index(s))]
            except ValueError as e:
                raise Invalid("Unknown scope") from e
            self._save()
            return rec.public()

    # ---- authentication ----------------------------------------------------
    def authenticate(self, token: str | None) -> Client | None:
        """The client behind a bearer token, or None. Constant-time on the digest; unknown ids cost the same."""
        if not token or len(token) > 200:
            return None
        parts = token.split("_", 2)
        cid = parts[1] if len(parts) == 3 and parts[0] == PREFIX else ""
        with self._lock:
            rec = self._records.get(cid)
            expected = rec.digest if rec else "0" * 64
            ok = hmac.compare_digest(_digest(token), expected) and rec is not None
            if not ok or rec is None:
                return None
            now = self._clock()
            rec.last_used_at = now
            self._dirty_at = self._dirty_at or now
            if now - self._flushed >= FLUSH_SECONDS:
                self._save()
            return Client(rec.id, rec.name, frozenset(Scope(s) for s in rec.scopes))

    def is_valid(self, client: Client) -> bool:
        """Still present (not revoked)? Long-lived sessions re-check this before the engine acts on their behalf."""
        with self._lock:
            return client.id in self._records

    def token_file(self, name: str) -> Path:
        return self.clients_dir / f"{slug(name)}.token"
