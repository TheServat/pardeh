"""SQL for the Hub bookkeeping tables (adapters/hub_schema.py). Plain SQL, one transaction per use case."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

from ...adapters.db import Database

NAMESPACE = uuid.UUID("6f1c2f5e-9d9e-5a53-8f0e-0d0a5c1b7a10")  # fixed: every device derives the same record id from a natural key


def record_id(collection: str, key: str) -> str:
    """Deterministic UUID (v5) of a record, so two devices that change the same thing address one record."""
    return str(uuid.uuid5(NAMESPACE, f"{collection}:{key}"))


def canonical(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest_of(data: Any) -> str:
    return hashlib.sha256(canonical(data).encode("utf-8")).hexdigest()[:32]


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass(frozen=True)
class OutboxRow:
    id: int
    collection: str
    record_id: str
    scope: str
    key: str
    hlc: str
    deleted: bool
    data: dict | None
    digest: str


def _outbox(r: sqlite3.Row) -> OutboxRow:
    return OutboxRow(r["id"], r["collection"], r["record_id"], r["scope"], r["key"], r["hlc"], bool(r["deleted"]),
                     json.loads(r["data"]) if r["data"] else None, r["digest"])


class HubStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    @contextmanager
    def applying(self) -> Iterator[sqlite3.Connection]:
        """One transaction that writes data received from the Hub: triggers are muted inside it (the flag is reset before
        the commit, so no other writer ever sees it)."""
        with self.db.tx() as c:
            c.execute("UPDATE hub_guard SET applying = 1")
            try:
                yield c
            finally:
                c.execute("UPDATE hub_guard SET applying = 0")

    # ---- key/value state ---------------------------------------------------
    def get(self, key: str, default: str = "", c: sqlite3.Connection | None = None) -> str:
        if c is not None:
            r = c.execute("SELECT value FROM hub_state WHERE key=?", (key,)).fetchone()
        else:
            with self.db.connect() as conn:
                r = conn.execute("SELECT value FROM hub_state WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def put(self, key: str, value: str, c: sqlite3.Connection | None = None) -> None:
        sql = "INSERT INTO hub_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value"
        if c is not None:
            c.execute(sql, (key, value))
        else:
            with self.db.tx() as conn:
                conn.execute(sql, (key, value))

    def delete_state(self, *keys: str) -> None:
        with self.db.tx() as c:
            c.executemany("DELETE FROM hub_state WHERE key=?", [(k,) for k in keys])

    # ---- dirty scopes --------------------------------------------------------
    @staticmethod
    def mark(c: sqlite3.Connection, collection: str, scope: str) -> None:
        c.execute("INSERT INTO hub_dirty(collection,scope,changed_ms) VALUES(?,?,?) "
                  "ON CONFLICT(collection,scope) DO UPDATE SET changed_ms=excluded.changed_ms", (collection, scope, now_ms()))

    def dirty_stats(self) -> tuple[int, int, int]:
        """(count, newest changed_ms, oldest changed_ms) of the scopes waiting for collection."""
        with self.db.connect() as c:
            r = c.execute("SELECT COUNT(*) n, COALESCE(MAX(changed_ms),0) hi, COALESCE(MIN(changed_ms),0) lo FROM hub_dirty "
                          "WHERE collection<>'share'").fetchone()
        return r["n"], r["hi"], r["lo"]

    def pending_count(self) -> int:
        with self.db.connect() as c:
            return c.execute("SELECT (SELECT COUNT(*) FROM hub_outbox) + (SELECT COUNT(*) FROM hub_dirty WHERE collection<>'share') n").fetchone()["n"]

    def share_dirty(self, limit: int) -> list[sqlite3.Row]:
        with self.db.connect() as c:
            return c.execute("SELECT scope, changed_ms FROM hub_dirty WHERE collection='share' ORDER BY changed_ms LIMIT ?", (limit,)).fetchall()

    def clear_share_dirty(self, scope: str, changed_ms: int) -> None:
        """Only if the mark is unchanged: a track edited meanwhile stays marked."""
        with self.db.tx() as c:
            c.execute("DELETE FROM hub_dirty WHERE collection='share' AND scope=? AND changed_ms<=?", (scope, changed_ms))

    # ---- outbox ---------------------------------------------------------------
    @staticmethod
    def put_outbox(c: sqlite3.Connection, collection: str, rid: str, scope: str, key: str, hlc: str, data: dict | None, digest: str) -> None:
        c.execute("INSERT INTO hub_outbox(collection,record_id,scope,key,hlc,deleted,data,digest) VALUES(?,?,?,?,?,?,?,?) "
                  "ON CONFLICT(collection,record_id) DO UPDATE SET scope=excluded.scope, key=excluded.key, hlc=excluded.hlc, "
                  "deleted=excluded.deleted, data=excluded.data, digest=excluded.digest",
                  (collection, rid, scope, key, hlc, 0 if data is not None else 1, canonical(data) if data is not None else None, digest))

    def outbox(self, collections: tuple[str, ...], limit: int) -> list[OutboxRow]:
        marks = ",".join("?" * len(collections))
        with self.db.connect() as c:
            return [_outbox(r) for r in c.execute(f"SELECT * FROM hub_outbox WHERE collection IN ({marks}) ORDER BY id LIMIT ?",
                                                  (*collections, limit))]

    def outbox_get(self, c: sqlite3.Connection, collection: str, rid: str) -> OutboxRow | None:
        r = c.execute("SELECT * FROM hub_outbox WHERE collection=? AND record_id=?", (collection, rid)).fetchone()
        return _outbox(r) if r else None

    def outbox_scope(self, c: sqlite3.Connection, collection: str, scope: str) -> list[OutboxRow]:
        return [_outbox(r) for r in c.execute("SELECT * FROM hub_outbox WHERE collection=? AND scope=?", (collection, scope))]

    # ---- meta (last known version of every record) -----------------------------
    @staticmethod
    def put_meta(c: sqlite3.Connection, collection: str, rid: str, scope: str, key: str, hlc: str, device: str, deleted: bool,
                 digest: str, applied: bool = True, payload: dict | None = None) -> None:
        c.execute("INSERT INTO hub_meta(collection,record_id,scope,key,hlc,device_id,deleted,digest,applied,payload) VALUES(?,?,?,?,?,?,?,?,?,?) "
                  "ON CONFLICT(collection,record_id) DO UPDATE SET scope=excluded.scope, key=excluded.key, hlc=excluded.hlc, "
                  "device_id=excluded.device_id, deleted=excluded.deleted, digest=excluded.digest, applied=excluded.applied, payload=excluded.payload",
                  (collection, rid, scope, key, hlc, device, 1 if deleted else 0, digest, 1 if applied else 0,
                   None if applied else canonical(payload)))

    @staticmethod
    def meta(c: sqlite3.Connection, collection: str, rid: str) -> sqlite3.Row | None:
        return c.execute("SELECT * FROM hub_meta WHERE collection=? AND record_id=?", (collection, rid)).fetchone()

    @staticmethod
    def meta_scope(c: sqlite3.Connection, collection: str, scope: str) -> list[sqlite3.Row]:
        return c.execute("SELECT * FROM hub_meta WHERE collection=? AND scope=? AND deleted=0", (collection, scope)).fetchall()

    @staticmethod
    def pending_meta(c: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
        return c.execute("SELECT * FROM hub_meta WHERE applied=0 AND deleted=0 LIMIT ?", (limit,)).fetchall()

    # ---- whole-account operations -------------------------------------------------
    def reset_account_data(self, c: sqlite3.Connection) -> None:
        """A different account signs in: nothing known about the old one may leak into the new one."""
        for table in ("hub_outbox", "hub_meta", "hub_dirty", "hub_remote_watch", "hub_shared"):
            c.execute(f"DELETE FROM {table}")
        c.execute("DELETE FROM hub_state WHERE key IN ('cursor','lib_cursor','last_sync_at','error')")
