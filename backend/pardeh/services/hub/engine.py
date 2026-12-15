"""The sync engine: local changes -> stamped outbox -> Hub, and Hub changes -> local tables.

Flow of one run (see HubService for scheduling):
  collect   dirty scopes (marked by triggers in the user's own transaction) -> stamped records in `hub_outbox`
  push      outbox -> POST /sync/push (<=200 records, <=64 KB each) and PUT /me/library/...; acknowledged rows are removed
  pull      GET /sync/pull?since=cursor -> merge into the local tables, the cursor moves in the same transaction
Failure model: a crash after the user's write loses nothing (the trigger mark is in that transaction); a crash after
collecting keeps the outbox; a crash after the push but before the acknowledgement resends the same (record, hlc), which
the Hub treats as a duplicate; a crash during the pull rolls the page and the cursor back together.
Merge rule: last writer wins by (hlc, device_id); a delete is a record with `deleted` and its own stamp (tombstone).
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from typing import Any, Callable

from ...domain.subtitles import parse_cues
from . import hlc as hlcmod
from .client import HubClient
from .errors import HubAuthError, HubBadResponse, HubError, HubRejected
from .mappers import LIB_COLLECTIONS, LIB_KINDS, LIB_LANGS, MAPPERS, SYNC_COLLECTIONS, Env, LibTrack
from .schemas import LibraryPage, LibraryWriteResult, SyncPull, SyncPushResult
from .store import HubStore, OutboxRow, digest_of, now_ms, record_id

log = logging.getLogger("pardeh.hub.sync")
MAX_BATCH = 200
MAX_RECORD_BYTES = 64 * 1024  # the Hub's per-record limit
MAX_BATCH_BYTES = 512 * 1024
COLLECT_CHUNK = 300
MAX_PAGES = 400  # safety bound for one pull (200 000 records)
TRACK_FETCH_MAX = 4 * 1024 * 1024
MAX_REJECTIONS = 5  # refusals with an unknown reason tolerated per record version before it is dropped
PERMANENT = {"invalid", "too_large", "immutable", "unknown_collection", "stale"}  # rejections that retrying cannot fix


class SyncEngine:
    def __init__(self, store: HubStore, client: HubClient, clock: hlcmod.HlcClock, env: Env) -> None:
        self.store, self.client, self.clock, self.env = store, client, clock, env
        self.skipped = 0  # received records that failed validation during this process lifetime (counted, never logged with content)

    @property
    def device_id(self) -> str:
        return self.env.device_id

    # ---- account binding ---------------------------------------------------
    def bind_account(self, account_id: int) -> None:
        """Called after sign-in. A different account than before starts from nothing (no data of the old one may leak into the
        new one); the same account keeps its cursor. Either way everything local is marked once so it reaches the Hub."""
        with self.store.db.tx() as c:
            if self.store.get("account_id", "", c) != str(account_id):
                self.store.reset_account_data(c)
                self.store.put("account_id", str(account_id), c)
                self.mark_all(c)
            elif not self.store.get("cursor", "", c):
                self.mark_all(c)

    def mark_all(self, c) -> None:
        for name, m in MAPPERS.items():
            for scope in m.scopes(c, self.env):
                HubStore.mark(c, name, scope)

    # ---- collect --------------------------------------------------------------
    def collect(self) -> int:
        total = 0
        while True:
            with self.store.db.tx() as c:
                n = self.collect_in(c)
                self.store.put("hlc", self.clock.last, c)
            total += n
            if n < COLLECT_CHUNK:
                return total

    def collect_in(self, c, limit: int = COLLECT_CHUNK) -> int:
        """Turn up to `limit` dirty scopes into stamped outbox records (inside the caller's transaction)."""
        rows = c.execute("SELECT collection, scope, changed_ms FROM hub_dirty WHERE collection<>'share' ORDER BY changed_ms LIMIT ?", (limit,)).fetchall()
        for r in rows:
            self._collect_scope(c, r["collection"], r["scope"], r["changed_ms"])
            c.execute("DELETE FROM hub_dirty WHERE collection=? AND scope=?", (r["collection"], r["scope"]))
        return len(rows)

    def _collect_scope(self, c, coll: str, scope: str, edited_ms: int) -> None:
        """Stamp with the time of the edit (not of the sync), so last-writer-wins follows what the user did last."""
        m = MAPPERS.get(coll)
        snap = m.snapshot(c, scope, self.env) if m else None
        if snap is None:
            return
        seen: set[str] = set()
        for key, data in snap.items():
            rid = m.rid(key)
            seen.add(rid)
            dg = digest_of(data)
            ref = self.store.outbox_get(c, coll, rid)
            known = (ref.digest, ref.deleted) if ref else None
            if known is None and (meta := self.store.meta(c, coll, rid)) is not None:
                known = (meta["digest"], bool(meta["deleted"]))
            if known is not None and known == (dg, False):
                continue  # nothing changed since the last version we sent or received
            self.store.put_outbox(c, coll, rid, scope, key, self.clock.stamp(edited_ms), data, dg)
        if m.append_only:
            return
        alive = {r["record_id"]: r["key"] for r in self.store.meta_scope(c, coll, scope) if not m.per_device or r["device_id"] == self.device_id}
        alive.update({o.record_id: o.key for o in self.store.outbox_scope(c, coll, scope) if not o.deleted})
        for rid, key in alive.items():
            if rid not in seen:  # existed before, gone now: a tombstone with its own stamp
                self.store.put_outbox(c, coll, rid, scope, key, self.clock.stamp(edited_ms), None, "")

    # ---- push: sync collections -------------------------------------------------
    def push_sync(self, cancel: threading.Event) -> int:
        sent = 0
        while not cancel.is_set():
            rows = self.store.outbox(SYNC_COLLECTIONS, MAX_BATCH)
            batch, size = [], 0
            for row in rows:
                change = self._change(row)
                n = len(str(change))
                if n > MAX_RECORD_BYTES:  # never accepted by the Hub: drop it rather than block the queue forever
                    self._drop(row, "too_large")
                    continue
                if batch and size + n > MAX_BATCH_BYTES:
                    break
                batch.append((row, change))
                size += n
            if not batch:
                return sent
            ident = hashlib.sha256((self.device_id + "|" + "|".join(f"{r.record_id}:{r.hlc}" for r, _ in batch)).encode()).hexdigest()[:40]
            res = self.client.request("POST", "/api/v1/sync/push", body={"device_id": self.device_id, "changes": [ch for _, ch in batch]},
                                      gzip_body=True, headers={"Idempotency-Key": ident}, cancel=cancel)
            result = HubClient.parse(SyncPushResult, res)
            progressed = self._acknowledge(batch, result)
            sent += progressed
            if not progressed:
                raise HubBadResponse("push not acknowledged")
        return sent

    @staticmethod
    def _change(row: OutboxRow) -> dict[str, Any]:
        ch: dict[str, Any] = {"collection": row.collection, "record_id": row.record_id, "hlc": row.hlc}
        if row.deleted:
            ch.update(deleted=True, data=None)
        else:
            ch["data"] = row.data
        return ch

    def _drop(self, row: OutboxRow, why: str) -> None:
        log.warning("dropping %s record that the Hub cannot take (%s)", row.collection, why)
        with self.store.db.tx() as c:
            c.execute("DELETE FROM hub_outbox WHERE id=? AND hlc=?", (row.id, row.hlc))

    def _acknowledge(self, batch: list[tuple[OutboxRow, dict]], result: SyncPushResult) -> int:
        by_key = {(r.collection, r.record_id): r for r, _ in batch}
        done = 0
        dropped = ""
        with self.store.db.tx() as c:
            for a in result.accepted:
                row = by_key.get((a.collection, a.record_id))
                if row is not None:
                    done += self._settle(c, row, row.hlc, self.device_id)
            for rej in result.rejected:
                row = by_key.get((rej.collection or "", rej.record_id or ""))
                if row is None:
                    continue
                if rej.reason == "quota_exceeded":
                    raise HubRejected(422, "quota_exceeded", "sync storage is full")
                if rej.reason == "invalid_hlc":
                    raise HubRejected(422, "invalid_hlc", "the clock of this computer is wrong")
                if rej.reason in PERMANENT:  # stale: the Hub has a newer version, the next pull brings it
                    log.info("hub refused a %s record: %s", row.collection, rej.reason)
                    c.execute("DELETE FROM hub_outbox WHERE id=? AND hlc=?", (row.id, row.hlc))
                    done += 1
                elif self._count_rejection(c, row) >= MAX_REJECTIONS:
                    # A reason we do not know, again and again: stop retrying this record (it would block the run forever)
                    # and show the run as failed once, with the Hub's own reason.
                    log.warning("hub keeps refusing a %s record (%s); dropping it", row.collection, rej.reason)
                    c.execute("DELETE FROM hub_outbox WHERE id=? AND hlc=?", (row.id, row.hlc))
                    dropped = rej.reason
            self.store.put("hlc", self.clock.last, c)
        if dropped:
            raise HubRejected(422, "push_rejected", f"the Hub refused a record ({dropped[:60]})")
        return done

    def _count_rejection(self, c, row: OutboxRow) -> int:
        """Persisted attempts for this exact version of a record (survives restarts; a newer version starts again)."""
        key = f"rej:{row.id}"
        at, _, n = self.store.get(key, "", c).partition("|")
        count = int(n) + 1 if at == row.hlc and n.isdigit() else 1
        self.store.put(key, f"{row.hlc}|{count}", c)
        return count

    def _settle(self, c, row: OutboxRow, hlc: str, device: str) -> int:
        """The Hub holds (row.record_id, hlc): remember it as the known version and remove the sent row unless a newer one replaced it."""
        c.execute("DELETE FROM hub_outbox WHERE id=? AND hlc=?", (row.id, row.hlc))
        self.store.put_meta(c, row.collection, row.record_id, row.scope, row.key, hlc, device, row.deleted, row.digest)
        return 1

    # ---- pull: sync collections ---------------------------------------------------
    def pull_sync(self, cancel: threading.Event) -> int:
        cursor = int(self.store.get("cursor", "0") or 0)
        applied, restarted = 0, False
        for _ in range(MAX_PAGES):
            if cancel.is_set():
                break
            page = self.client.get_model(SyncPull, "/api/v1/sync/pull", query={"since": cursor, "limit": 500}, cancel=cancel)
            if page.full_resync_required:
                # The Hub compacted tombstones past our cursor: read everything again. Local data stays; records that were deleted
                # elsewhere meanwhile may linger here until they change (documented in docs/hub.md).
                if restarted:
                    raise HubBadResponse("resync loop")
                cursor, restarted = 0, True
                self.store.put("cursor", "0")
                continue
            applied += self._apply_page(page)
            if not page.has_more:
                break
            if page.cursor <= cursor:
                raise HubBadResponse("pull cursor did not advance")
            cursor = page.cursor
        return applied

    def _apply_page(self, page: SyncPull) -> int:
        n = 0
        with self.store.applying() as c:
            self.collect_in(c, 10**9)  # local edits so far get their stamps first, so per-record comparison below is exact
            for ch in page.changes:
                self.clock.observe(ch.hlc, now_ms())
                if ch.collection in SYNC_COLLECTIONS and ch.device_id != self.device_id:
                    n += self._apply_change(c, ch)
            self.store.put("cursor", str(page.cursor), c)
            self.store.put("hlc", self.clock.last, c)
        return n

    def _apply_change(self, c, ch) -> int:
        m = MAPPERS[ch.collection]
        meta = self.store.meta(c, ch.collection, ch.record_id)
        if meta is not None and not hlcmod.wins(ch.hlc, ch.device_id, meta["hlc"], meta["device_id"]):
            return 0  # an older or repeated version
        out = self.store.outbox_get(c, ch.collection, ch.record_id)
        if out is not None and hlcmod.wins(out.hlc, self.device_id, ch.hlc, ch.device_id):
            return 0  # our own unsent change is newer: it wins when pushed
        if out is not None:
            c.execute("DELETE FROM hub_outbox WHERE id=?", (out.id,))
        if ch.deleted:
            if meta is not None and not meta["deleted"]:
                m.remove(c, meta["key"], meta["scope"], self.env, ch.device_id)
            self.store.put_meta(c, ch.collection, ch.record_id, meta["scope"] if meta else "", meta["key"] if meta else "", ch.hlc, ch.device_id, True, "")
            return 1
        data = m.parse(ch.data or {})
        if data is None:
            self.skipped += 1  # not valid for this collection (a newer or hostile client): ignore, keep going
            return 0
        applied = m.apply(c, data, self.env, ch.device_id)
        scope = m.scope_of(c, data) or ""
        self.store.put_meta(c, ch.collection, ch.record_id, scope, m.key_of(c, data, ch.device_id), ch.hlc, ch.device_id, False,
                            digest_of(ch.data), applied, None if applied else data)
        return 1

    def reconcile_pending(self) -> int:
        """Apply received records that were waiting for their video (it may have been downloaded since)."""
        n = 0
        with self.store.applying() as c:
            for r in self.store.pending_meta(c, 200):
                m, payload = MAPPERS.get(r["collection"]), r["payload"]
                if m is None or not payload:
                    continue
                if m.apply(c, json.loads(payload), self.env, r["device_id"]):
                    self.store.put_meta(c, r["collection"], r["record_id"], r["scope"], r["key"], r["hlc"], r["device_id"], False, r["digest"])
                    n += 1
        return n

    # ---- the private library (PUT /me/library/...) -----------------------------------
    def push_library(self, cancel: threading.Event) -> int:
        sent = 0
        rows = sorted(self.store.outbox(LIB_COLLECTIONS, 500), key=lambda r: (r.collection != "lib_track", r.id))  # tracks first
        for row in rows:
            if cancel.is_set():
                break
            yt, _, lang = row.scope.partition("|")
            body: dict[str, Any] = {"device_id": self.device_id, "hlc": row.hlc}
            if row.deleted:
                body["deleted"] = True
            if row.collection == "lib_track":
                path = f"/api/v1/me/library/videos/{yt}/tracks/{lang}/main"
                if not row.deleted:
                    body.update(content=row.data["content"], meta=row.data["meta"])
            else:
                path = f"/api/v1/me/library/videos/{yt}"
                if not row.deleted:
                    body["video"] = row.data
            try:
                res = self.client.request("PUT", path, body=body, gzip_body=True, cancel=cancel)
            except HubRejected as e:
                if e.error == "quota_exceeded":
                    raise
                self._drop(row, f"HTTP {e.status}")  # invalid content or an id the Hub refuses: retrying cannot help
                continue
            r = HubClient.parse(LibraryWriteResult, res)
            self.clock.observe(r.hlc, now_ms())
            with self.store.db.tx() as c:
                self._settle(c, row, r.hlc or row.hlc, r.device_id or self.device_id)
                self.store.put("hlc", self.clock.last, c)
            sent += 1
        return sent

    def pull_library(self, cancel: threading.Event, fetch_track: Callable[[str, str, threading.Event], str | None],
                     write_track: Callable[[int, str, str, str], None]) -> int:
        """Receive what other devices (the phone, another PC) changed: progress, and tracks this computer does not have yet.

        The cursor is persisted only after every item of its page was handled, so nothing is skipped for good:
        * a failed track fetch or a cancel keeps the cursor where it was (the page is read again next run; applying is
          idempotent through the per-record version check). A page that keeps failing is let through after HOLD_TRIES runs.
        * an item whose video is not downloaded yet is remembered (`lib_pending`); once that video exists the whole
          library is read again from the start, which applies it."""
        cursor = int(self.store.get("lib_cursor", "0") or 0)
        if cursor and self._pending_video_arrived():
            cursor = 0
            self.store.put("lib_cursor", "0")
        got, restarted = 0, False
        for _ in range(MAX_PAGES):
            if cancel.is_set():
                break
            page = self.client.get_model(LibraryPage, "/api/v1/me/library", query={"since": cursor, "limit": 100}, cancel=cancel)
            if page.full_resync_required:
                if restarted:
                    raise HubBadResponse("resync loop")
                cursor, restarted = 0, True
                self.store.put("lib_cursor", "0")
                continue
            complete = True
            for item in page.items:
                if cancel.is_set():
                    complete = False
                    break
                try:
                    if not item.deleted:
                        got += self._apply_item(item, cancel, fetch_track, write_track)
                except HubAuthError:
                    raise  # sign-in problems surface as such, not as a deferred item
                except HubError as e:  # a track could not be fetched now: retry the page next run
                    log.info("library item %s deferred: %s", item.yt_id, e.code)
                    complete = False
                self.clock.observe(item.hlc, now_ms())
            if not complete and not cancel.is_set() and self._hold_exhausted(cursor):
                log.warning("library page after cursor %s kept failing; moving on", cursor)
                complete = True
            if not complete:
                break  # the cursor stays: nothing past the unfinished item is marked as received
            self.store.put("lib_hold", "")
            self.store.put("lib_cursor", str(page.cursor))
            if not page.has_more:
                break
            if page.cursor <= cursor:
                raise HubBadResponse("library cursor did not advance")
            cursor = page.cursor
        return got

    HOLD_TRIES = 5
    PENDING_MAX = 5000

    def _hold_exhausted(self, cursor: int) -> bool:
        """Count consecutive unfinished runs on the same cursor; True when the limit is reached (the page is then accepted)."""
        at, _, n = self.store.get("lib_hold", "").partition("|")
        tries = int(n) + 1 if at == str(cursor) and n.isdigit() else 1
        if tries >= self.HOLD_TRIES:
            self.store.put("lib_hold", "")
            return True
        self.store.put("lib_hold", f"{cursor}|{tries}")
        return False

    def _pending_ids(self) -> set[str]:
        try:
            return set(json.loads(self.store.get("lib_pending", "[]") or "[]"))
        except ValueError:
            return set()

    def _remember_pending(self, yt: str) -> None:
        ids = self._pending_ids()
        if yt not in ids and len(ids) < self.PENDING_MAX:
            ids.add(yt)
            self.store.put("lib_pending", json.dumps(sorted(ids)))

    def _pending_video_arrived(self) -> bool:
        """True (and the list is cleared) when a video that was missing when its library item arrived exists now."""
        from .mappers import _video
        ids = self._pending_ids()
        if not ids:
            return False
        with self.store.db.connect() as c:
            arrived = any(_video(c, yt) is not None for yt in ids)
        if arrived:
            self.store.put("lib_pending", "[]")  # items that are still missing re-register themselves during the re-read
        return arrived

    def _apply_item(self, item, cancel, fetch_track, write_track) -> int:
        from .mappers import _video  # local lookup helper
        with self.store.db.connect() as c:
            v = _video(c, item.yt_id)
        if v is None:
            self._remember_pending(item.yt_id)  # not downloaded yet: applied by the re-read once it is
            return 0
        if v["no_sync"]:
            return 0
        n = 0
        rid = record_id("lib_video", item.yt_id)
        with self.store.applying() as c:
            meta = self.store.meta(c, "lib_video", rid)
            newer = meta is None or hlcmod.wins(item.hlc, item.device_id, meta["hlc"], meta["device_id"])
            if newer and item.video and item.device_id != self.device_id and item.video.position_s is not None:
                from .mappers import Positions
                Positions().write(c, v, {"position_s": max(0.0, item.video.position_s), "watched": bool(item.video.watched)}, self.env)
                self.store.put_meta(c, "lib_video", rid, item.yt_id, item.yt_id, item.hlc, item.device_id, False, meta["digest"] if meta else "")
                n += 1
        for t in item.tracks:
            if t.deleted or t.lang not in LIB_LANGS or t.device_id == self.device_id or cancel.is_set():
                continue  # (tombstones of tracks never delete local subtitles: a deletion elsewhere is not a deletion here)
            n += self._apply_track(item.yt_id, v["id"], t, cancel, fetch_track, write_track)
        return n

    def _apply_track(self, yt: str, vid: int, t, cancel, fetch_track, write_track) -> int:
        scope = f"{yt}|{t.lang}"
        rid = record_id("lib_track", scope)
        with self.store.db.connect() as c:
            meta = self.store.meta(c, "lib_track", rid)
            has_local = c.execute("SELECT 1 FROM subtitles WHERE video_id=? AND lang=?", (vid, t.lang)).fetchone() is not None
            queued = bool(self.store.outbox_scope(c, "lib_track", scope)) or c.execute(
                "SELECT 1 FROM hub_dirty WHERE collection='lib_track' AND scope=?", (scope,)).fetchone() is not None
        if meta is not None and not hlcmod.wins(t.hlc, t.device_id, meta["hlc"], meta["device_id"]):
            return 0
        if has_local and (meta is None or queued):
            return 0  # the user's own track, not yet in sync with the Hub: never overwritten by what arrives
        text = fetch_track(yt, t.lang, cancel)
        if not text or not parse_cues(text):
            return 0
        kind = str((t.meta or {}).get("kind") or "")
        write_track(vid, t.lang, kind if kind in LIB_KINDS else "synced", text)
        with self.store.db.tx() as c:
            # The digest of what is now on disk, so the trigger mark the write left does not send the same track back.
            snap = LibTrack().snapshot(c, scope, self.env) or {}
            self.store.put_meta(c, "lib_track", rid, scope, scope, t.hlc, t.device_id, False, digest_of(snap[scope]) if scope in snap else "")
        return 1
