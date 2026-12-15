"""Persistent job queue (SQLite) with lanes, retries with backoff, cancellation and live events."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable

from ..adapters.db import Database
from ..domain.errors import Cancelled, NotFound, PardehError

log = logging.getLogger("pardeh.jobs")
MAX_ATTEMPTS = 3
ACTIVE = ("queued", "running")


class EventBus:
    """Fan-out of job events to SSE subscribers (thread -> asyncio bridge)."""

    def __init__(self) -> None:
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._lock = threading.Lock()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        with self._lock:
            self._subs.append((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs = [s for s in self._subs if s[1] is not q]

    def publish(self, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subs)
        for loop, q in subs:
            def put(q=q) -> None:
                if q.full():  # slow consumer: drop oldest rather than block producers
                    q.get_nowait()
                q.put_nowait(event)
            try:
                loop.call_soon_threadsafe(put)
            except RuntimeError:  # loop closed
                pass


@dataclass
class JobContext:
    job_id: int
    payload: dict[str, Any]
    cancel: threading.Event
    _queue: "JobQueue"
    _last: float = 0.0
    _max: float = 0.0
    final_message: str = ""  # a handler may leave a short result summary (e.g. translation cost) shown on the finished job

    def progress(self, fraction: float, message: str = "") -> None:
        fraction = self._max = max(self._max, min(max(fraction, 0.0), 1.0))  # real, monotonic per attempt
        now = time.monotonic()
        if now - self._last < 0.4 and fraction < 1:  # throttle DB writes
            return
        self._last = now
        self._queue._update(self.job_id, progress=round(fraction, 4), message=message)


Handler = Callable[[JobContext], None]


class JobQueue:
    LANE_OF = {"resolve": "net", "download": "net", "subtitles": "net", "transcribe": "gpu", "translate": "gpu",
               "summarize": "net", "chapters": "net", "subcheck": "net", "hubsync": "hub"}  # hubsync has its own lane: a long download queue must not delay sync (and vice versa)

    def __init__(self, db: Database, bus: EventBus, lane_limits: Callable[[], dict[str, int]]) -> None:
        self.db, self.bus, self._limits = db, bus, lane_limits
        self.handlers: dict[str, Handler] = {}
        self._events: dict[int, threading.Event] = {}
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="job")
        self._thread: threading.Thread | None = None

    # ---- lifecycle -----------------------------------------------------
    def start(self) -> None:
        self._recover()
        self._thread = threading.Thread(target=self._loop, name="job-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            for ev in self._events.values():
                ev.set()  # cancellation propagates to running handlers
        self._wake.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _recover(self) -> None:
        """Jobs interrupted by a crash/restart go back to the queue (handlers are resumable)."""
        with self.db.tx() as c:
            c.execute("UPDATE jobs SET status='failed', message='Interrupted too many times' WHERE status='running' AND attempts>=?", (MAX_ATTEMPTS,))
            c.execute("UPDATE jobs SET status='queued', message='Resumed after restart', not_before=0, updated_at=datetime('now') WHERE status='running'")

    # ---- API -----------------------------------------------------------
    def enqueue(self, kind: str, dedupe_key: str, payload: dict[str, Any], title: str = "") -> tuple[dict[str, Any], bool]:
        """Idempotent: an active job with the same key is returned instead of a duplicate."""
        lane = self.LANE_OF[kind]
        jid, created = None, False
        for _ in range(3):  # the active twin may finish between our insert and our lookup: then the insert simply succeeds
            try:
                with self.db.tx() as c:
                    jid = c.execute("INSERT INTO jobs(kind,lane,dedupe_key,payload,title) VALUES(?,?,?,?,?)",
                                    (kind, lane, dedupe_key, json.dumps(payload), title)).lastrowid
                created = True
                break
            except sqlite3.IntegrityError:
                with self.db.connect() as c:
                    row = c.execute("SELECT id FROM jobs WHERE dedupe_key=? AND status IN ('queued','running')", (dedupe_key,)).fetchone()
                if row is not None:
                    jid = row["id"]  # idempotent: hand back the existing job
                    break
        if jid is None:
            raise RuntimeError("Could not enqueue the job")  # three lost races in a row: report instead of returning nothing
        job = self.get(jid)
        if created:
            self.bus.publish({"type": "job", "job": job})
            self._wake.set()
        return job, created

    def get(self, job_id: int) -> dict[str, Any]:
        with self.db.connect() as c:
            row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise NotFound("Job not found")
        return self._public(row)

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.db.connect() as c:
            return [self._public(r) for r in c.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,))]

    def cancel(self, job_id: int) -> dict[str, Any]:
        with self.db.tx() as c:
            cur = c.execute("UPDATE jobs SET status='cancelled', message='Cancelled', updated_at=datetime('now') WHERE id=? AND status='queued'", (job_id,))
            if cur.rowcount == 0:
                c.execute("UPDATE jobs SET cancel_requested=1 WHERE id=? AND status='running'", (job_id,))
        with self._lock:
            ev = self._events.get(job_id)
        if ev:
            ev.set()
        return self._publish(job_id)

    def retry(self, job_id: int) -> dict[str, Any]:
        old = self.get(job_id)
        if old["status"] not in ("failed", "cancelled"):
            return old
        job, _ = self.enqueue(old["kind"], old["dedupe_key"], old["payload"], old["title"])
        return job

    def clear_finished(self) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM jobs WHERE status IN ('done','failed','cancelled')")
        self.bus.publish({"type": "cleared"})

    # ---- internals -----------------------------------------------------
    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        d.pop("cancel_requested", None)
        return d

    def _publish(self, job_id: int) -> dict[str, Any]:
        job = self.get(job_id)
        self.bus.publish({"type": "job", "job": job})
        return job

    def _update(self, job_id: int, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        with self.db.tx() as c:
            c.execute(f"UPDATE jobs SET {cols}, updated_at=datetime('now') WHERE id=?", (*fields.values(), job_id))
        self._publish(job_id)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._schedule()
            except Exception:  # scheduler must never die
                log.exception("scheduler error")
            self._wake.wait(1.0)
            self._wake.clear()

    def _schedule(self) -> None:
        limits = self._limits()
        for lane, limit in limits.items():
            with self.db.connect() as c:
                running = c.execute("SELECT COUNT(*) n FROM jobs WHERE lane=? AND status='running'", (lane,)).fetchone()["n"]
                rows = c.execute("SELECT id FROM jobs WHERE lane=? AND status='queued' AND not_before<=? ORDER BY id LIMIT ?",
                                 (lane, time.time(), max(limit - running, 0))).fetchall()
            for r in rows:
                with self.db.tx() as c:  # claim atomically
                    claimed = c.execute("UPDATE jobs SET status='running', attempts=attempts+1, message='', updated_at=datetime('now') "
                                        "WHERE id=? AND status='queued'", (r["id"],)).rowcount
                if claimed:
                    ev = threading.Event()
                    with self._lock:
                        self._events[r["id"]] = ev
                    self._publish(r["id"])
                    self._pool.submit(self._run, r["id"], ev)

    def _run(self, job_id: int, cancel: threading.Event) -> None:
        job = self.get(job_id)
        ctx = JobContext(job_id, job["payload"], cancel, self)
        try:
            if cancel.is_set():
                raise Cancelled()
            self.handlers[job["kind"]](ctx)
            self._update(job_id, status="done", progress=1.0, message=ctx.final_message)
        except Cancelled:
            self._update(job_id, status="cancelled", message="Cancelled")
        except Exception as e:
            self._on_error(job_id, job["attempts"], e)
        finally:
            with self._lock:
                self._events.pop(job_id, None)
            self._wake.set()

    def _on_error(self, job_id: int, attempts: int, e: Exception) -> None:
        msg = str(e)[:500] or type(e).__name__
        retryable = not isinstance(e, (PardehError, NotImplementedError)) and attempts < MAX_ATTEMPTS and not self._stop.is_set()
        if retryable:
            delay = min(5 * 2 ** (attempts - 1), 120) * random.uniform(0.8, 1.2)  # exponential backoff + jitter
            log.warning("job %s failed (attempt %s), retrying in %.0fs: %s", job_id, attempts, delay, msg)
            self._update(job_id, status="queued", message=f"Retrying: {msg}", not_before=time.time() + delay)
        else:
            log.error("job %s failed: %s", job_id, msg)
            self._update(job_id, status="failed", message=msg)
