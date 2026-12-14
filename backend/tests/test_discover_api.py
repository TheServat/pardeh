from __future__ import annotations

import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from pardeh.adapters.llm import LlmError
from pardeh.adapters.ytdlp import Entry, Feed, Probe
from pardeh.api.app import create_app
from pardeh.config import AppConfig
from pardeh.domain.errors import NeedsCookies
from pardeh.domain.subtitles import Cue

from .conftest import FakeDownloader, FakeStt, FakeTranslator, wait_jobs

ARTICLE = "# عنوان\n\n> **TL;DR** خلاصه\n\n## بخش یک\nمتن [00:30] و [99:59].\n\n## نکات کلیدی\n- نکته [01:00]\n"


class FakeLlm:
    provider, model = "gemini", "fake-model"

    def __init__(self, owner) -> None:
        self.owner = owner

    def complete(self, system, user, *, json_mode=False, max_tokens=2048, cancel=None):
        self.owner.calls.append((system[:20], json_mode))
        if self.owner.error:
            raise self.owner.error
        if json_mode:
            return '{"chapters":[{"time":"00:00","title":"Intro"},{"time":"00:40","title":"Main part"}]}'
        return "- [00:05] a note" if system.startswith("You take notes") else ARTICLE


class FakeFactory:
    def __init__(self) -> None:
        self.calls: list = []
        self.error: Exception | None = None

    def ensure_ready(self, task, provider=None):
        return None

    def for_task(self, task, provider=None):
        return FakeLlm(self)


class FeedDownloader(FakeDownloader):
    def __init__(self, sample) -> None:
        super().__init__(sample)
        self.feed_ids = ["aaaaaaaaaa1", "aaaaaaaaaa2", "aaaaaaaaaa3", "aaaaaaaaaa4", "aaaaaaaaaa5"]
        self.feed_error: Exception | None = None
        self.feed_calls = 0
        self.chapters: list = []

    def list_feed(self, url, limit):
        self.feed_calls += 1
        if self.feed_error:
            raise self.feed_error
        return Feed("Some Channel", "channel", [Entry(i, f"Title {i}", f"https://www.youtube.com/watch?v={i}", 10) for i in self.feed_ids][:limit])

    def probe(self, url, max_height):
        p = super().probe(url, max_height)
        p.chapters = self.chapters
        return p


@pytest.fixture
def denv(tmp_path, sample_mp4):
    dl, stt = FeedDownloader(sample_mp4), FakeStt()
    app = create_app(AppConfig(data_dir=tmp_path / "data"), dl, lambda: stt, lambda: FakeTranslator())
    with TestClient(app) as client:
        client.dl, client.svc = dl, app.state.svc
        client.llm = FakeFactory()
        app.state.svc.discover.use_llm_factory(client.llm)
        yield client


def make_video(c, with_subs=True, title="Talk") -> int:
    lib = c.svc.lib
    vid = lib.add_local_video(title, 120.0, "x.mp4")
    if with_subs:
        lib.save_subtitle(vid, "en", "manual", [Cue(1, 4, "Hello and welcome to the talk"), Cue(40, 45, "Now the main part begins"),
                                                Cue(70, 75, "Persian سلام دنیا")])
    return vid


# ---- summaries -------------------------------------------------------------------
def test_summary_job_cache_force_and_stale(denv):
    vid = make_video(denv)
    body = {"lang": "fa", "length": "short"}
    assert denv.get(f"/api/videos/{vid}/summary?lang=fa&length=short").status_code == 404
    r = denv.post(f"/api/videos/{vid}/summary", json=body)
    assert r.status_code == 202 and r.json()["cached"] is False
    wait_jobs(denv)
    s = denv.get(f"/api/videos/{vid}/summary?lang=fa&length=short").json()
    assert s["markdown"].startswith("# عنوان") and "[99:59]" not in s["markdown"] and "[00:30]" in s["markdown"]
    assert s["model"] == "fake-model" and s["stale"] is False
    n = len(denv.llm.calls)
    again = denv.post(f"/api/videos/{vid}/summary", json=body).json()
    assert again == {"cached": True, "job": None} and len(denv.llm.calls) == n  # same transcript: no LLM call
    denv.post(f"/api/videos/{vid}/summary", json={**body, "force": True})
    wait_jobs(denv)
    assert len(denv.llm.calls) == n + 1  # notes come from the chunk cache, only the final article is regenerated
    denv.svc.lib.save_subtitle(vid, "en", "edited", [Cue(1, 4, "Totally different words now")])
    assert denv.get(f"/api/videos/{vid}/summary?lang=fa&length=short").json()["stale"] is True
    assert denv.get(f"/api/videos/{vid}/summary?lang=en&length=short").status_code == 404  # languages are separate


def test_summary_export_links_and_validation(denv):
    vid = denv.svc.lib.upsert_youtube_video("abcdefghijk", "T", 120, "https://www.youtube.com/watch?v=abcdefghijk")
    denv.svc.lib.save_subtitle(vid, "en", "manual", [Cue(1, 4, "Hello there my friend")])
    denv.post(f"/api/videos/{vid}/summary", json={"lang": "en", "length": "detailed"})
    wait_jobs(denv)
    md = denv.get(f"/api/videos/{vid}/summary.md?lang=en&length=detailed")
    assert "attachment" in md.headers["content-disposition"] and "https://youtu.be/abcdefghijk?t=30" in md.text
    assert denv.post(f"/api/videos/{vid}/summary", json={"lang": "de"}).status_code == 422
    assert denv.delete(f"/api/videos/{vid}/summary?lang=en&length=detailed").status_code == 204
    assert denv.get(f"/api/videos/{vid}/summary?lang=en&length=detailed").status_code == 404


def test_summary_without_transcript_or_key_fails_early(denv):
    vid = make_video(denv, with_subs=False)
    r = denv.post(f"/api/videos/{vid}/summary", json={})
    assert r.status_code == 422 and r.json()["detail"].startswith("no_transcript")
    from pardeh.services.llm_factory import LlmFactory
    denv.svc.discover.use_llm_factory(LlmFactory(denv.svc.settings))  # real factory, no key stored
    vid2 = make_video(denv, title="Other")
    r = denv.post(f"/api/videos/{vid2}/summary", json={"provider": "openrouter"})
    assert r.status_code == 502 and r.json()["detail"].startswith("llm_missing_key")


def test_summary_provider_failure_becomes_coded_job_failure(denv):
    vid = make_video(denv)
    denv.llm.error = LlmError("llm_unreachable", "Ollama is not reachable")
    denv.post(f"/api/videos/{vid}/summary", json={})
    jobs = wait_jobs(denv)
    j = [x for x in jobs if x["kind"] == "summarize"][0]
    assert j["status"] == "failed" and j["message"].startswith("llm_unreachable") and j["attempts"] == 1  # no blind retries


def test_concurrent_summary_submits_do_the_work_once(denv):
    vid = make_video(denv)
    results: list[dict] = []

    def go():
        results.append(denv.post(f"/api/videos/{vid}/summary", json={}).json())

    ts = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    wait_jobs(denv)
    # How many jobs exist depends on timing (a submit that arrives after the job finished may enqueue a job that
    # finds the cached summary and returns at once). The guarantee is that the work runs once: the unique active
    # dedupe key joins racing submits, and the handler re-checks the cache before calling the LLM.
    assert len(results) == 4 and all(r["cached"] or r["job"] for r in results)
    final_calls = [c for c in denv.llm.calls if c[0].startswith("You write a clear")]
    assert len(final_calls) == 1 and len(denv.llm.calls) == 2  # one map (one chunk) and one final article


# ---- chapters --------------------------------------------------------------------
def test_chapters_from_youtube_are_stored_and_win_over_llm(denv):
    denv.dl.chapters = [(0.0, "Intro"), (30.0, "Part one"), (31.0, "too close")]
    denv.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=abcdefghijk"})
    wait_jobs(denv)
    vid = denv.get("/api/videos").json()[0]["id"]
    ch = denv.get(f"/api/videos/{vid}/chapters").json()
    assert ch["source"] == "youtube" and [c["title"] for c in ch["chapters"]] == ["Intro", "Part one"]
    denv.svc.lib.save_subtitle(vid, "en", "manual", [Cue(1, 4, "Hello world")])
    denv.post(f"/api/videos/{vid}/chapters/generate", json={})
    wait_jobs(denv)
    assert denv.get(f"/api/videos/{vid}/chapters").json()["source"] == "youtube"  # authoritative


def test_chapters_generated_on_demand_and_deleted(denv):
    vid = make_video(denv)
    assert denv.get(f"/api/videos/{vid}/chapters").json() == {"source": None, "chapters": []}
    assert denv.post(f"/api/videos/{vid}/chapters/generate", json={}).status_code == 202
    wait_jobs(denv)
    ch = denv.get(f"/api/videos/{vid}/chapters").json()
    assert ch["source"] == "llm" and ch["chapters"][0]["start"] == 0 and len(ch["chapters"]) == 2
    assert denv.delete(f"/api/videos/{vid}/chapters").status_code == 204
    assert denv.get("/api/videos/9999/chapters").status_code == 404


# ---- search ----------------------------------------------------------------------
def test_search_groups_highlights_and_follows_track_changes(denv):
    a, b = make_video(denv, title="Alpha"), make_video(denv, title="Beta")
    denv.svc.lib.save_subtitle(b, "fa", "manual", [Cue(5, 8, "می‌خواهم درباره‌ی برنامه‌نویسی صحبت کنم")])
    r = denv.get("/api/search?q=main part").json()
    assert [g["video_id"] for g in r["groups"]] == [a, b] or {g["video_id"] for g in r["groups"]} == {a, b}
    hit = r["groups"][0]["hits"][0]
    assert hit["start"] == 40 and any(s["hit"] and s["text"].lower() == "main" for s in hit["segments"])
    fa = denv.get("/api/search?q=برنامه&lang=fa").json()["groups"]
    assert [g["video_id"] for g in fa] == [b] and fa[0]["hits"][0]["lang"] == "fa"
    assert denv.get("/api/search?q=برنامه&lang=en").json()["groups"] == []
    denv.svc.lib.save_subtitle(a, "en", "edited", [Cue(1, 2, "completely new words")])  # replaced track: old cues gone
    assert a not in [g["video_id"] for g in denv.get("/api/search?q=main part").json()["groups"]]
    assert [g["video_id"] for g in denv.get("/api/search?q=completely").json()["groups"]] == [a]
    denv.svc.lib.delete_subtitle(a, "en")
    assert denv.get("/api/search?q=completely").json()["groups"] == []
    denv.svc.lib.delete_video(b)
    assert denv.get("/api/search?q=برنامه").json()["groups"] == []  # cascade removes the index rows


def test_search_is_injection_safe_and_backfills_old_tracks(denv):
    vid = make_video(denv)
    for q in ['"', "a OR", "NEAR(", "*", "col:x", "'; DROP TABLE cues;--"]:
        assert denv.get("/api/search", params={"q": q}).status_code == 200
    with sqlite3.connect(denv.svc.cfg.db_path) as raw:  # simulate a library that predates the feature
        raw.execute("DELETE FROM cues")
    assert denv.get("/api/search?q=welcome").json()["indexing"] is True
    assert denv.svc.discover.search.backfill() >= 0
    import time
    for _ in range(50):
        if denv.get("/api/search?q=welcome").json()["groups"]:
            break
        time.sleep(0.1)
    assert [g["video_id"] for g in denv.get("/api/search?q=welcome").json()["groups"]] == [vid]
    assert denv.post("/api/search/reindex").json() == {"indexed": 0}  # idempotent


# ---- subscriptions ---------------------------------------------------------------
CH = "https://www.youtube.com/@somechannel"


def test_subscription_first_check_backfills_few_and_marks_rest_seen(denv):
    r = denv.post("/api/subscriptions", json={"url": CH, "backfill": 2, "max_height": 360, "translate": False})
    assert r.status_code == 201
    sid = r.json()["id"]
    wait_jobs(denv)
    sub = denv.get(f"/api/subscriptions").json()[0]
    assert sub["title"] == "Some Channel" and sub["last_error"] == "" and sub["last_checked_at"]
    assert sorted(denv.dl.downloads) == ["aaaaaaaaaa1", "aaaaaaaaaa2"]
    denv.dl.feed_ids.insert(0, "aaaaaaaaaa9")  # a new upload
    denv.post(f"/api/subscriptions/{sid}/check")
    wait_jobs(denv)
    assert sorted(denv.dl.downloads) == ["aaaaaaaaaa1", "aaaaaaaaaa2", "aaaaaaaaaa9"]  # only the new one, old ones stay seen
    assert denv.post("/api/subscriptions", json={"url": CH}).json()["id"] == sid  # double submit: same row
    assert denv.post("/api/subscriptions", json={"url": "https://example.com/x"}).status_code == 422


def test_subscription_failures_back_off_and_bot_check_cools_down(denv):
    denv.dl.feed_error = NeedsCookies("needs_cookies")
    sid = denv.post("/api/subscriptions", json={"url": CH}).json()["id"]
    wait_jobs(denv)
    sub = denv.get("/api/subscriptions").json()[0]
    assert sub["last_error"] == "needs_cookies" and sub["fail_count"] == 1 and sub["next_check_at"] > 0
    svc = denv.svc.discover.subs
    calls = denv.dl.feed_calls
    assert svc.tick() == 0 and denv.dl.feed_calls == calls  # global cool-down: no retry storm
    denv.dl.feed_error = RuntimeError("timeout: slow")
    denv.patch(f"/api/subscriptions/{sid}", json={"paused": True})
    assert svc.tick() == 0  # paused: never checked
    denv.patch(f"/api/subscriptions/{sid}", json={"paused": False})  # resume clears the error state
    assert denv.get("/api/subscriptions").json()[0]["last_error"] == ""
    assert denv.delete(f"/api/subscriptions/{sid}").status_code == 204
    assert denv.get("/api/subscriptions").json() == []


def test_subscription_options_reach_the_download(denv):
    denv.dl.feed_ids = ["aaaaaaaaaa1"]
    denv.post("/api/subscriptions", json={"url": CH, "max_height": 360, "auto_subs": False, "backfill": 1})
    wait_jobs(denv)
    dl_job = [j for j in denv.get("/api/jobs").json() if j["kind"] == "download"][0]
    assert dl_job["payload"]["max_height"] == 360 and dl_job["payload"]["auto_subs"] is False


# ---- schema ----------------------------------------------------------------------
def test_migration_3_applies_even_when_a_higher_version_is_recorded(tmp_path):
    from pardeh.adapters.db import Database
    path = tmp_path / "m.db"
    Database(path)
    with sqlite3.connect(path) as raw:
        raw.execute("DELETE FROM schema_version WHERE version=3")
        raw.executescript("DROP TABLE subscription_seen; DROP TABLE subscriptions; DROP TABLE chapters; DROP TABLE summaries;"
                          "DROP TABLE cue_fts; DROP TABLE cues;")
    db = Database(path)
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0] == 0
        c.execute("SELECT * FROM cue_fts LIMIT 1")
