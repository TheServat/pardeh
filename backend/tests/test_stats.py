"""Statistics: watch time written from position saves, review log, streak and top sources."""
from __future__ import annotations

from datetime import date, timedelta

from pardeh.services.stats import review_streak, source_of
from .conftest import wait_jobs
from .test_learning import vid  # noqa: F401  (fixture)


def test_source_prefers_channel_then_host_then_local():
    assert source_of("Chan", "https://youtu.be/x") == "Chan"
    assert source_of(None, "https://www.example.com/v") == "example.com"
    assert source_of("  ", None) == ""


def test_review_streak_counts_back_from_today_or_yesterday():
    today = date(2026, 12, 14)
    days = {(today - timedelta(days=i)).isoformat() for i in (0, 1, 2, 4)}
    assert review_streak(days, today) == 3
    assert review_streak({(today - timedelta(days=i)).isoformat() for i in (1, 2)}, today) == 2  # today still open
    assert review_streak({(today - timedelta(days=2)).isoformat()}, today) == 0
    assert review_streak(set(), today) == 0


def _pos(env, vid, p):
    assert env.post(f"/api/videos/{vid}/position", json={"position": p}).status_code == 204


def test_watch_time_counts_forward_progress_only_and_is_replay_safe(env, vid):  # noqa: F811
    for p in (5, 5, 10, 8, 10, 200, 205):  # repeat, back, re-forward, a seek of 190 s (ignored)
        _pos(env, vid, p)
    # 0->5 (5) + 5->10 (5) + 8->10 (2) + 200->205 (5); repeats, the backward step and the seek add nothing
    today = env.get("/api/stats").json()["watch_days"][-1]
    assert today["seconds"] == 17.0
    with env.svc.db.connect() as c:
        assert c.execute("SELECT COUNT(*) n FROM watch_days").fetchone()["n"] == 1  # one row per day and video


def test_stats_overview_shape_with_words_reviews_and_sources(env, vid):  # noqa: F811
    s = env.get("/api/stats").json()
    assert len(s["watch_days"]) == 30 and s["watch_total_seconds"] == 0
    wid = env.post("/api/vocabulary", json={"word": "hello", "meaning": "x", "sentence": "Hello there", "video_id": vid, "at": 0}).json()["id"]
    env.post("/api/words/known", json={"word": "cat"})
    assert env.post(f"/api/vocabulary/{wid}/review", json={"quality": 2, "seen_reps": 0}).json()["applied"]
    env.post(f"/api/vocabulary/{wid}/review", json={"quality": 2, "seen_reps": 0})  # duplicate: not applied, not logged
    s = env.get("/api/stats").json()
    assert s["words"] == {"saved_total": 1, "saved_recent": 1, "known": 1}
    assert s["reviews"] == {"total": 1, "recent": 1, "streak_days": 1}
    assert s["top_sources"] == [{"name": "", "kind": "local", "videos": 1, "seconds": 0.0}]


def test_download_stores_the_channel_and_sources_group_by_it(env):
    env.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=abcdefghijk"})
    wait_jobs(env)
    src = env.get("/api/stats").json()["top_sources"]
    assert src[0]["name"] == "Test Channel" and src[0]["kind"] == "channel" and src[0]["videos"] == 1
