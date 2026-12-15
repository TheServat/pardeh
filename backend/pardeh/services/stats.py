"""Learning statistics: watch time per day, words saved and reviewed, review streak and top sources (plain SQL aggregates)."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from typing import Any, Callable
from urllib.parse import urlparse

from ..adapters.db import Database

DAYS = 30
TOP_SOURCES = 8


def source_of(channel: str | None, source_url: str | None) -> str:
    """Group by channel when the yt-dlp info had one, else by the host of the source URL, else local files."""
    if channel and channel.strip():
        return channel.strip()
    try:
        host = (urlparse(source_url).hostname or "") if source_url else ""
    except ValueError:
        host = ""
    return host.removeprefix("www.") or ""


def review_streak(days: set[str], today: date) -> int:
    """Consecutive days with a review, counting back from today (or from yesterday when today has none yet)."""
    day = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while day.isoformat() in days:
        n += 1
        day -= timedelta(days=1)
    return n


class Stats:
    def __init__(self, db: Database, clock: Callable[[], float] = time.time) -> None:
        self.db, self._clock = db, clock

    def overview(self) -> dict[str, Any]:
        now = self._clock()
        today = datetime.fromtimestamp(now).date()
        first = today - timedelta(days=DAYS - 1)
        since_ts = int(datetime.combine(first, datetime.min.time()).timestamp())
        with self.db.connect() as c:
            # Watch time of this computer plus what the user's other devices synced through the Hub (hub_remote_watch).
            per_day = {r["day"]: r["s"] for r in c.execute(
                "SELECT day, SUM(seconds) s FROM (SELECT day, seconds FROM watch_days UNION ALL SELECT day, seconds FROM hub_remote_watch) "
                "WHERE day>=? GROUP BY day", (first.isoformat(),))}
            watch_total = c.execute("SELECT (SELECT COALESCE(SUM(seconds),0) FROM watch_days) + (SELECT COALESCE(SUM(seconds),0) FROM hub_remote_watch) s").fetchone()["s"]
            vocab = c.execute("SELECT COUNT(*) n, COALESCE(SUM(created_at>=datetime(?,'unixepoch')),0) recent FROM vocabulary", (since_ts,)).fetchone()
            rev = c.execute("SELECT COUNT(*) n, COALESCE(SUM(at>=?),0) recent FROM review_log", (since_ts,)).fetchone()
            review_days = {r["d"] for r in c.execute("SELECT DISTINCT date(at,'unixepoch','localtime') d FROM review_log")}
            known = c.execute("SELECT COUNT(*) n FROM known_words").fetchone()["n"]
            videos = c.execute("SELECT id, channel, source_url FROM videos").fetchall()
            secs = {r["video_id"]: r["s"] for r in c.execute("SELECT video_id, SUM(seconds) s FROM watch_days GROUP BY video_id")}
        groups: dict[str, dict[str, Any]] = {}
        for v in videos:
            key = source_of(v["channel"], v["source_url"])
            g = groups.setdefault(key, {"name": key, "kind": "channel" if v["channel"] else "host" if key else "local", "videos": 0, "seconds": 0.0})
            g["videos"] += 1
            g["seconds"] += secs.get(v["id"], 0.0)
        top = sorted(groups.values(), key=lambda g: (-g["seconds"], -g["videos"], g["name"]))[:TOP_SOURCES]
        return {
            "watch_days": [{"day": (first + timedelta(days=i)).isoformat(),
                            "seconds": round(per_day.get((first + timedelta(days=i)).isoformat(), 0.0), 1)} for i in range(DAYS)],
            "watch_total_seconds": round(watch_total, 1),
            "words": {"saved_total": vocab["n"], "saved_recent": int(vocab["recent"]), "known": known},
            "reviews": {"total": rev["n"], "recent": int(rev["recent"]), "streak_days": review_streak(review_days, today)},
            "top_sources": [{**g, "seconds": round(g["seconds"], 1)} for g in top],
        }
