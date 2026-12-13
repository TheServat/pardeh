"""Subscriptions: follow a YouTube channel or playlist; a scheduler enqueues new videos for download.

Safety against retry storms: a check is a job with a per-subscription dedupe key (single flight); failures back off
exponentially (bounded) per subscription; a bot check / cookies error also pauses every subscription for a cool-down;
one check enqueues a bounded number of videos.
"""
from __future__ import annotations

import logging
import random
import threading
import time
from typing import Any, Callable

from ..adapters.db import Database
from ..adapters.ytdlp import Downloader
from ..domain.errors import Invalid, NeedsCookies, NotFound
from ..domain.urls import validate_http_url, youtube_playlist_id
from .cookies import CookieStore
from .jobs import JobContext, JobQueue
from .pipelines import Pipelines
from .settings import SettingsStore

log = logging.getLogger("pardeh.subscriptions")
FEED_LIMIT = 30  # newest entries looked at per check
MAX_NEW_PER_CHECK = 25
MAX_SUBSCRIPTIONS = 100
BACKOFF_BASE = 15 * 60.0
BACKOFF_CAP = 24 * 3600.0
BOT_COOLDOWN = 6 * 3600.0
TICK_SECONDS = 60.0
_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com")


def validate_feed_url(url: str) -> str:
    url = validate_http_url(url)
    from urllib.parse import urlparse
    p = urlparse(url)
    if p.hostname not in _HOSTS:
        raise Invalid("Only YouTube channel or playlist URLs can be followed")
    first = [x for x in p.path.split("/") if x][:1]
    is_channel = bool(first) and (first[0].startswith("@") or first[0] in ("channel", "c", "user"))
    if not is_channel and not youtube_playlist_id(url):
        raise Invalid("Use a channel (youtube.com/@name) or playlist URL")
    return url


def next_delay(fail_count: int, interval: float, needs_cookies: bool = False, rng: Callable[[], float] = random.random) -> float:
    """Seconds until the next check: the normal interval with jitter, or bounded exponential backoff after failures."""
    jitter = 0.9 + 0.2 * rng()
    if fail_count <= 0:
        return interval * jitter
    base = max(interval, BOT_COOLDOWN) if needs_cookies else BACKOFF_BASE
    return min(base * 2 ** (fail_count - 1), BACKOFF_CAP) * jitter


class SubscriptionService:
    def __init__(self, db: Database, settings: SettingsStore, queue: JobQueue, pipes: Pipelines, dl: Downloader,
                 cookies: CookieStore, clock: Callable[[], float] = time.time) -> None:
        self.db, self.settings, self.queue, self.pipes, self.dl, self.cookies = db, settings, queue, pipes, dl, cookies
        self._clock = clock
        self._cool_until = 0.0  # global cool-down after a bot check
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        queue.handlers["subcheck"] = self.run_check

    # ---- CRUD --------------------------------------------------------------------
    @staticmethod
    def _public(r) -> dict[str, Any]:
        d = dict(r)
        for k in ("auto_subs", "translate", "paused"):
            d[k] = bool(d[k])
        return d

    def list(self) -> list[dict[str, Any]]:
        with self.db.connect() as c:
            return [self._public(r) for r in c.execute("SELECT * FROM subscriptions ORDER BY id DESC")]

    def get(self, sub_id: int) -> dict[str, Any]:
        with self.db.connect() as c:
            r = c.execute("SELECT * FROM subscriptions WHERE id=?", (sub_id,)).fetchone()
        if r is None:
            raise NotFound("Subscription not found")
        return self._public(r)

    def add(self, url: str, max_height: int | None, auto_subs: bool, translate: bool, backfill: int) -> dict[str, Any]:
        url = validate_feed_url(url)
        kind = "playlist" if "list=" in url else "channel"
        with self.db.tx() as c:  # unique url + count check in one transaction: double submit returns the same row
            row = c.execute("SELECT id FROM subscriptions WHERE url=?", (url,)).fetchone()
            if row:
                return self.get(row["id"])
            if c.execute("SELECT COUNT(*) n FROM subscriptions").fetchone()["n"] >= MAX_SUBSCRIPTIONS:
                raise Invalid("Too many subscriptions")
            sid = c.execute("INSERT INTO subscriptions(url,title,kind,max_height,auto_subs,translate,initial_backfill) VALUES(?,?,?,?,?,?,?)",
                            (url, url, kind, max_height or self.settings.get().download_max_height, int(auto_subs), int(translate), backfill)).lastrowid
        self.check_now(sid)
        return self.get(sid)

    def update(self, sub_id: int, patch: dict[str, Any]) -> dict[str, Any]:
        cols = {k: (int(v) if isinstance(v, bool) else v) for k, v in patch.items() if k in ("max_height", "auto_subs", "translate", "paused")}
        if cols:
            with self.db.tx() as c:
                if "paused" in cols and not cols["paused"]:
                    cols.update(fail_count=0, last_error="", next_check_at=0)  # resuming means "check soon", errors forgotten
                cur = c.execute(f"UPDATE subscriptions SET {', '.join(f'{k}=?' for k in cols)} WHERE id=?", (*cols.values(), sub_id))
                if cur.rowcount == 0:
                    raise NotFound("Subscription not found")
        return self.get(sub_id)

    def delete(self, sub_id: int) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM subscriptions WHERE id=?", (sub_id,))

    def check_now(self, sub_id: int) -> dict[str, Any]:
        sub = self.get(sub_id)
        job, _ = self.queue.enqueue("subcheck", f"subcheck:{sub_id}", {"subscription_id": sub_id}, sub["title"] or sub["url"])
        return job

    # ---- the check job -----------------------------------------------------------
    def run_check(self, ctx: JobContext) -> None:
        sid = ctx.payload["subscription_id"]
        try:
            sub = self.get(sid)
        except NotFound:
            return  # deleted while queued
        if sub["paused"]:
            return
        interval = self.settings.get().subscription_check_hours * 3600
        s = self.settings.get()
        ctx.progress(0.0, "checking")
        try:
            self.dl.set_cookies(s.cookies_from_browser, s.cookies_file or self.cookies.path_if_present())
            feed = self.dl.list_feed(sub["url"], FEED_LIMIT)
            new = self._enqueue_new(sub, feed)
        except NeedsCookies:
            self._cool_until = self._clock() + BOT_COOLDOWN
            self._record(sid, "needs_cookies", interval, needs_cookies=True)
            return
        except Exception as e:  # network, timeout, extractor errors: recorded, never retried by the queue (no storms)
            self._record(sid, ("timeout" if "timeout" in str(e).lower() else str(e))[:300] or type(e).__name__, interval)
            return
        now = self._clock()
        with self.db.tx() as c:
            c.execute("UPDATE subscriptions SET title=?, last_checked_at=?, last_error='', fail_count=0, next_check_at=? WHERE id=?",
                      (feed.title or sub["title"], now, now + next_delay(0, interval), sid))
        ctx.progress(1.0, f"{new} new")

    def _enqueue_new(self, sub: dict[str, Any], feed) -> int:
        with self.db.connect() as c:
            seen = {r["yt_id"] for r in c.execute("SELECT yt_id FROM subscription_seen WHERE subscription_id=?", (sub["id"],))}
        fresh = [e for e in feed.entries if e.id not in seen]
        first_run = not seen and sub["last_checked_at"] is None  # a failed first check is retried as a first check
        take = fresh[:sub["initial_backfill"]] if first_run else fresh[:MAX_NEW_PER_CHECK]  # feeds are newest first
        skipped = [e for e in fresh if e not in take] if first_run else []  # older back catalogue: marked seen, not downloaded
        opts = {"max_height": sub["max_height"], "auto_subs": sub["auto_subs"], "translate": sub["translate"]}
        for e in take:
            self.pipes.queue_video(e.id, e.title, e.duration, e.url, opts)
        with self.db.tx() as c:
            c.executemany("INSERT OR IGNORE INTO subscription_seen(subscription_id,yt_id) VALUES(?,?)",
                          [(sub["id"], e.id) for e in take + skipped])
        return len(take)

    def _record(self, sid: int, error: str, interval: float, needs_cookies: bool = False) -> None:
        now = self._clock()
        with self.db.tx() as c:
            row = c.execute("SELECT fail_count FROM subscriptions WHERE id=?", (sid,)).fetchone()
            if row is None:
                return
            fails = row["fail_count"] + 1
            c.execute("UPDATE subscriptions SET last_error=?, fail_count=?, next_check_at=? WHERE id=?",  # last_checked_at = last success
                      (error, fails, now + next_delay(fails, interval, needs_cookies), sid))

    # ---- scheduler ---------------------------------------------------------------
    def tick(self) -> int:
        """Enqueue a check for every due, unpaused subscription (single flight via the job dedupe key)."""
        now = self._clock()
        if now < self._cool_until:
            return 0
        with self.db.connect() as c:
            due = [r["id"] for r in c.execute("SELECT id FROM subscriptions WHERE paused=0 AND next_check_at<=? ORDER BY next_check_at LIMIT 20", (now,))]
        n = 0
        for sid in due:
            try:
                self.check_now(sid)
                n += 1
            except NotFound:
                pass
        return n

    def start(self) -> None:
        if self._thread:
            return
        self._thread = threading.Thread(target=self._loop, name="subscriptions", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        self._stop.wait(random.uniform(5, 30))  # jitter: not every start hits YouTube at the same instant
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                log.exception("subscription tick failed")
            self._stop.wait(TICK_SECONDS * random.uniform(0.8, 1.2))
