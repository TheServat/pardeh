"""HubService: wires account, sync engine, library sync and community sharing, and schedules the background work.

Scheduling (never blocks local use): a small thread watches for work and enqueues ONE job kind, `hubsync`, in the existing job
queue (dedupe key `hubsync` = single flight: two tabs or clicks never run two syncs; an in-process lock backs it up).
  * on change: debounced (a burst of edits, a video's position saves, makes one run), but never starved: after MAX_WAIT_MS
    of continuous changes it runs anyway; at least MIN_GAP seconds between runs
  * periodically (PERIOD) to pull what other devices changed
  * paused while the reachability service says pisheyar.com and its fallback are unreachable (not counted as a failure)
  * after a failure: exponential backoff with jitter, reset by "Sync now"
Failures are shown inline in the status (a stable error code), never as toasts.
"""
from __future__ import annotations

import logging
import random
import threading
import time
import uuid
from typing import Any, Callable

import httpx

from ...adapters.db import Database
from ...domain.subtitles import parse_cues
from ..jobs import JobContext, JobQueue
from ..library import Library
from ..reachability import SiteReachability
from ..settings import SettingsStore
from .auth import HubAuth
from .client import HubClient
from .community import Community
from .engine import TRACK_FETCH_MAX, SyncEngine
from .errors import HubAuthError, HubError, HubRejected, HubUnavailable
from .hlc import HlcClock
from .mappers import Env
from .schemas import Me, SyncStatus
from .servers import configured_servers
from .store import HubStore

log = logging.getLogger("pardeh.hub")
PERIOD = 300.0
DEBOUNCE_MS = 5_000
MAX_WAIT_MS = 60_000
MIN_GAP = 15.0
TICK = 2.0
BACKOFF_BASE, BACKOFF_CAP = 30.0, 900.0


class HubService:
    def __init__(self, db: Database, settings: SettingsStore, lib: Library, queue: JobQueue, site: SiteReachability,
                 transport: httpx.BaseTransport | None = None, clock: Callable[[], float] = time.time,
                 servers: Callable[[], tuple[str, ...]] = configured_servers, sleep: Callable[[float, threading.Event | None], bool] | None = None) -> None:
        self.settings, self.lib, self.queue, self.site, self._clock, self._configured = settings, lib, queue, site, clock, servers
        self.store = HubStore(db)
        self.device_id = self.store.get("device_id") or self._new_device_id()
        self.clock = HlcClock(self.store.get("hlc", "0"))
        self.auth = HubAuth(self.store, settings, self._ordered_servers, clock)
        self.client = HubClient(self._ordered_servers, self.auth.token, self.auth.on_unauthorized, transport=transport, sleep=sleep)
        self.auth.client = self.client
        self.auth.on_signed_in = self._signed_in
        self.auth.bind_account = lambda account_id: self.engine.bind_account(account_id)
        self.env = Env(settings, self._read_track, self.device_id)
        self.engine = SyncEngine(self.store, self.client, self.clock, self.env)
        self.community = Community(self.client, self.store, lib, settings, self._reachable, clock)
        self._run_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._syncing = False
        self._error: str | None = None
        self._offline = False
        self._failures = 0
        self._next_attempt = 0.0
        self._last_start = 0.0
        self._manual = False
        self._quota: dict[str, int] | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        queue.handlers["hubsync"] = self.handle_job
        settings.listeners.append(self._settings_changed)

    # ---- lifecycle ------------------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="hub-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self.auth.cancel()
        self.client.close()

    def _new_device_id(self) -> str:
        device = "desk-" + uuid.uuid4().hex[:8]
        self.store.put("device_id", device)
        return device

    # ---- servers -----------------------------------------------------------------------
    def _ordered_servers(self) -> list[str]:
        """The server that answered the reachability check first goes first; the others follow in the fixed order."""
        servers = list(self._configured())
        via = self.site.status().via
        return [via, *[s for s in servers if s != via]] if via in servers else servers

    def _reachable(self) -> bool:
        return self.site.status().reachable

    # ---- local helpers ---------------------------------------------------------------------
    def _read_track(self, video_id: int, lang: str) -> str | None:
        try:
            return self.lib.subtitle_file(video_id, lang).read_text("utf-8")
        except OSError:
            return None

    def _write_track(self, video_id: int, lang: str, kind: str, text: str) -> None:
        self.lib.save_subtitle(video_id, lang, kind, parse_cues(text), provider="oly-sync")

    def _fetch_track(self, yt: str, lang: str, cancel: threading.Event) -> str | None:
        try:
            res = self.client.request("GET", f"/api/v1/me/library/videos/{yt}/tracks/{lang}/main", cancel=cancel, max_bytes=TRACK_FETCH_MAX)
        except HubRejected as e:
            if e.status in (404, 410):
                return None  # the track is gone on the Hub: nothing to fetch, not a failure
            raise
        # any other HubError (unreachable, auth, bad response) propagates: the engine keeps its cursor and retries the page
        return res.text()

    def _settings_changed(self, keys: set[str]) -> None:
        from .mappers import SYNCED_SETTINGS
        with self.store.db.tx() as c:
            for k in keys & set(SYNCED_SETTINGS):
                self.store.mark(c, "settings", k)
        if keys & {"hub_sync", "share_subtitles"}:
            self._wake.set()

    def _signed_in(self, me: Me) -> None:
        self.engine.bind_account(me.id)
        self.request_sync()

    # ---- public use cases ---------------------------------------------------------------------
    def request_sync(self) -> None:
        """"Sync now": clears any backoff and queues a run (an active run is reused, see JobQueue.enqueue)."""
        with self._state_lock:
            self._next_attempt, self._manual = 0.0, True
        self._wake.set()
        self._enqueue()

    def sign_out(self) -> None:
        self.auth.sign_out()
        with self._state_lock:
            self._error, self._failures, self._quota = None, 0, None

    def status(self) -> dict[str, Any]:
        signed = self.auth.signed_in()
        s = self.settings.get()
        reach = self.site.status()
        enabled = signed and (s.hub_sync or s.share_subtitles)
        with self._state_lock:
            if not enabled:
                state = "disabled"
            elif self._syncing:
                state = "syncing"
            elif self._error:
                state = "error"
            elif self._offline or not reach.reachable:
                state = "offline"
            else:
                state = "idle"
            error, quota = self._error, self._quota
        last = self.store.get("last_sync_at")
        return {"servers": [x for x in self._configured()], "reachable": reach.reachable, "via": reach.via, "signed_in": signed,
                "account": self.auth.account(), "auth_error": None if signed else self.auth.auth_error(), "signin": self.auth.view(),
                "sync": {"enabled": bool(enabled), "state": state, "last_sync_at": float(last) if last else None,
                         "pending": self.store.pending_count() if signed else 0, "error": error if enabled else None, "quota": quota}}

    # ---- the job ---------------------------------------------------------------------------------
    def handle_job(self, ctx: JobContext) -> None:
        self.run_sync(ctx.cancel)

    def run_sync(self, cancel: threading.Event) -> None:
        if not self._run_lock.acquire(blocking=False):
            return  # single flight: a run is already going
        try:
            s = self.settings.get()
            if not self.auth.signed_in() or not (s.hub_sync or s.share_subtitles):
                return
            with self._state_lock:
                self._syncing, self._manual = True, False
            error: str | None = None
            try:
                if s.hub_sync:
                    self._sync_stages(cancel)
                if s.share_subtitles and not cancel.is_set():
                    self.community.share_pending(cancel)
                if not cancel.is_set():
                    self.store.put("last_sync_at", str(self._clock()))
            except HubAuthError:
                error = "hub_auth"
            except HubUnavailable:
                error = None if not self.site.status(force=True).reachable else "hub_unreachable"  # offline is a pause, not a failure
                self._offline = error is None
            except HubError as e:
                error = e.code
            except Exception:  # never kill the job runner; the details stay in the log without any record content
                log.exception("sync failed")
                error = "hub_error"
            with self._state_lock:
                self._syncing = False
                self._error = error
                if error and error != "hub_auth":
                    self._failures += 1
                    self._next_attempt = self._clock() + min(BACKOFF_CAP, BACKOFF_BASE * 2 ** (self._failures - 1)) * random.uniform(0.8, 1.2)
                elif not error:
                    self._failures, self._next_attempt = 0, 0.0
        finally:
            self._run_lock.release()

    def _sync_stages(self, cancel: threading.Event) -> None:
        e = self.engine
        e.reconcile_pending()
        e.collect()
        e.push_sync(cancel)
        e.pull_sync(cancel)
        e.reconcile_pending()
        e.push_library(cancel)
        e.pull_library(cancel, self._fetch_track, self._write_track)
        try:
            st = self.client.get_model(SyncStatus, "/api/v1/sync/status", cancel=cancel, retries=0)
            self._quota = {"bytes": st.bytes, "quota_bytes": st.quota_bytes}
        except HubError:
            pass  # the quota line is informational

    # ---- scheduler --------------------------------------------------------------------------------
    def _enqueue(self) -> None:
        with self.store.db.tx() as c:
            c.execute("DELETE FROM jobs WHERE kind='hubsync' AND status IN ('done','failed','cancelled')")  # the sync job is not user-facing history
        self._last_start = self._clock()
        self.queue.enqueue("hubsync", "hubsync", {}, title="Pisheyar Hub")

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                log.exception("hub scheduler")
            self._wake.wait(TICK)
            self._wake.clear()

    def tick(self) -> bool:
        """One scheduling decision; True when a run was queued."""
        s = self.settings.get()
        if not self.auth.signed_in() or not (s.hub_sync or s.share_subtitles):
            return False
        now = self._clock()
        with self._state_lock:
            if now < self._next_attempt or self._syncing:
                return False
        if not self.site.status().reachable:
            self._offline = True  # paused: nothing is attempted while the Hub cannot be reached
            return False
        self._offline = False
        dirty, newest, oldest = self.store.dirty_stats()
        outbox = self.store.pending_count() - dirty
        share = bool(self.store.share_dirty(1)) and s.share_subtitles
        ms = int(now * 1000)
        quiet = dirty > 0 and (ms - newest >= DEBOUNCE_MS or ms - oldest >= MAX_WAIT_MS)
        due = (now - self._last_start >= PERIOD) or self._manual
        if (due or outbox > 0 or quiet or share) and now - self._last_start >= MIN_GAP:
            self._enqueue()
            return True
        return False
