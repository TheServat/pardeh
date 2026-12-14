"""Vocabulary, spaced repetition, bookmarks, sync offsets, cue editing, sprites and continue watching."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from pardeh.domain.srs import AGAIN, EASY, GOOD, HARD, CardState, review
from pardeh.domain.subtitles import Cue
from pardeh.services.vocabulary import normalize_word


@pytest.fixture
def vid(env, sample_mp4):
    vid = env.post("/api/videos/import", json={"path": str(sample_mp4), "title": "Local"}).json()["id"]
    env.svc.lib.save_subtitle(vid, "en", "manual", [Cue(0, 1, "Hello there"), Cue(1, 2, "Second line")])
    return vid


# ---- pure SRS -----------------------------------------------------------
def test_srs_again_relearns_soon_and_lowers_ease():
    s = review(CardState(2.5, 10, 4, 0), AGAIN, 1000)
    assert (s.reps, s.interval_days, s.due_at) == (0, 0, 1600) and s.ease == pytest.approx(2.3)


def test_srs_intervals_grow_and_ease_is_bounded():
    s = CardState()
    days = []
    for _ in range(4):
        s = review(s, GOOD, 0)
        days.append(s.interval_days)
    assert days[:2] == [1, 3] and days[2] > days[1] and days[3] > days[2]
    hard = CardState(1.3, 5, 3, 0)
    assert review(hard, HARD, 0).ease == 1.3
    assert review(CardState(3.0, 5, 3, 0), EASY, 0).ease == 3.0
    with pytest.raises(ValueError):
        review(s, 9, 0)


def test_normalize_word():
    assert normalize_word(" “Hello,” ") == "hello"
    assert normalize_word("don’t") == "don't"
    for bad in ("", "123", "a b", "x" * 50, "سلام"):
        with pytest.raises(Exception):
            normalize_word(bad)


# ---- words --------------------------------------------------------------
def test_lookup_translates_once_then_serves_the_cache(env):
    calls = []
    real = env.svc.pipes._translator_factory

    class Counting:
        def translate(self, *a):
            calls.append(a[0])
            return real().translate(*a)
    env.svc.pipes._translator_factory = lambda: Counting()
    a = env.get("/api/words/lookup", params={"word": "Hello!"}).json()
    b = env.get("/api/words/lookup", params={"word": "hello"}).json()
    assert a == {"word": "hello", "meaning": "fa:hello", "cached": False} and b["cached"] is True
    assert calls == [["hello"]]
    assert env.get("/api/words/lookup", params={"word": "12 3"}).status_code == 422


def test_concurrent_lookups_hit_the_provider_once(env):
    calls = []

    class Slow:
        def translate(self, lines, *a):
            calls.append(lines)
            time.sleep(0.2)
            return ["معنی"]
    env.svc.pipes._translator_factory = lambda: Slow()
    with ThreadPoolExecutor(5) as ex:
        out = list(ex.map(lambda _: env.get("/api/words/lookup", params={"word": "window"}).json()["meaning"], range(5)))
    assert out == ["معنی"] * 5 and len(calls) == 1


def test_lookup_reports_provider_failure_without_caching(env):
    class Broken:
        def translate(self, *a):
            raise RuntimeError("secret internal detail")
    env.svc.pipes._translator_factory = lambda: Broken()
    r = env.get("/api/words/lookup", params={"word": "table"})
    assert r.status_code == 503 and "secret" not in r.text
    env.svc.pipes._translator_factory = lambda: type("Ok", (), {"translate": lambda s, l, *a: ["میز"]})()
    assert env.get("/api/words/lookup", params={"word": "table"}).json()["meaning"] == "میز"


def test_save_word_is_idempotent_and_listed_searchable_deletable(env, vid):
    body = {"word": "Hello", "meaning": "سلام", "sentence": "Hello there", "sentence_fa": "سلام", "video_id": vid, "at": 0.5}
    a = env.post("/api/vocabulary", json=body).json()
    b = env.post("/api/vocabulary", json=body).json()
    assert a["id"] == b["id"] and a["word"] == "hello" and a["video_title"] == "Local"
    env.post("/api/vocabulary", json={**body, "word": "there", "meaning": "آنجا"})
    out = env.get("/api/vocabulary").json()
    assert out["total"] == 2 and out["due"] == 2 and len(out["items"]) == 2
    assert [w["word"] for w in env.get("/api/vocabulary", params={"q": "سل"}).json()["items"]] == ["hello"]
    assert env.get("/api/vocabulary", params={"q": "%"}).json()["items"] == []  # wildcards are escaped
    assert env.post("/api/vocabulary", json={**body, "video_id": 999}).status_code == 404
    assert env.delete(f"/api/vocabulary/{a['id']}").status_code == 204
    assert env.delete(f"/api/vocabulary/{a['id']}").status_code == 204
    assert env.get("/api/vocabulary").json()["total"] == 1


def test_word_survives_video_deletion(env, vid):
    w = env.post("/api/vocabulary", json={"word": "line", "sentence": "Second line", "video_id": vid}).json()
    env.delete(f"/api/videos/{vid}")
    item = env.get("/api/vocabulary").json()["items"][0]
    assert item["id"] == w["id"] and item["video_id"] is None


def test_review_applies_once_per_card_state(env, vid):
    w = env.post("/api/vocabulary", json={"word": "line", "video_id": vid}).json()
    first = env.post(f"/api/vocabulary/{w['id']}/review", json={"quality": 2, "seen_reps": 0}).json()
    assert first["applied"] and first["card"]["reps"] == 1 and first["card"]["interval_days"] == 1
    again = env.post(f"/api/vocabulary/{w['id']}/review", json={"quality": 2, "seen_reps": 0}).json()  # retry / stale tab
    assert not again["applied"] and again["card"]["reps"] == 1
    assert env.get("/api/vocabulary", params={"due": "true"}).json()["items"] == []
    assert env.post("/api/vocabulary/999/review", json={"quality": 1, "seen_reps": 0}).status_code == 404
    assert env.post(f"/api/vocabulary/{w['id']}/review", json={"quality": 7, "seen_reps": 1}).status_code == 422


# ---- bookmarks / offsets ----------------------------------------------------
def test_bookmarks_dedupe_per_slot_and_notes(env, vid):
    a = env.post(f"/api/videos/{vid}/bookmarks", json={"at": 12.34}).json()
    b = env.post(f"/api/videos/{vid}/bookmarks", json={"at": 12.31, "note": "idiom"}).json()
    assert a["id"] == b["id"] and b["at_ms"] == 12300 and b["note"] == "idiom"
    c = env.post(f"/api/videos/{vid}/bookmarks", json={"at": 12.3}).json()  # empty note keeps the old one
    assert c["note"] == "idiom"
    env.post(f"/api/videos/{vid}/bookmarks", json={"at": 1})
    assert [x["at_ms"] for x in env.get(f"/api/videos/{vid}/bookmarks").json()] == [1000, 12300]
    assert env.patch(f"/api/videos/{vid}/bookmarks/{a['id']}", json={"note": "new"}).json()["note"] == "new"
    assert env.delete(f"/api/videos/{vid}/bookmarks/{a['id']}").status_code == 204
    assert len(env.get(f"/api/videos/{vid}/bookmarks").json()) == 1
    assert env.post("/api/videos/999/bookmarks", json={"at": 1}).status_code == 404
    assert env.post(f"/api/videos/{vid}/bookmarks", json={"at": -1}).status_code == 422


def test_offsets_are_absolute_stepped_and_validated(env, vid):
    assert env.get(f"/api/videos/{vid}/offsets").json() == {}
    assert env.put(f"/api/videos/{vid}/offsets/en", json={"offset": 0.34}).json() == {"en": 0.3}
    assert env.put(f"/api/videos/{vid}/offsets/en", json={"offset": 0.34}).json() == {"en": 0.3}  # retry
    env.put(f"/api/videos/{vid}/offsets/fa", json={"offset": -1.5})
    assert env.get(f"/api/videos/{vid}/offsets").json() == {"en": 0.3, "fa": -1.5}
    assert env.put(f"/api/videos/{vid}/offsets/en", json={"offset": 0}).json() == {"fa": -1.5}
    assert env.put(f"/api/videos/{vid}/offsets/en", json={"offset": 500}).status_code == 422
    assert env.put(f"/api/videos/{vid}/offsets/xx", json={"offset": 1}).status_code == 422


# ---- cue editor ---------------------------------------------------------
def test_edit_cue_keeps_a_backup_and_marks_track_edited(env, vid):
    r = env.put(f"/api/videos/{vid}/subtitles/en/cues/1", json={"text": "Edited\n\n\nline --> x", "expected": "Second line"})
    assert r.status_code == 200 and r.json()["text"] == "Edited\nline -> x"
    again = env.put(f"/api/videos/{vid}/subtitles/en/cues/1", json={"text": "Edited\nline -> x", "expected": "Edited\nline -> x"})
    assert again.status_code == 200
    env.put(f"/api/videos/{vid}/subtitles/en/cues/1", json={"text": "Third"})
    sub = env.svc.lib.subtitle_file(vid, "en")
    assert "Second line" in sub.with_name("en.orig.vtt").read_text("utf-8")  # first version never overwritten
    assert [c.text for c in env.svc.lib.load_subtitle(vid, "en")] == ["Hello there", "Third"]
    assert env.svc.lib.subtitle_info(vid, "en")["kind"] == "edited"


def test_edit_cue_rejects_stale_missing_and_invalid(env, vid):
    url = f"/api/videos/{vid}/subtitles/en/cues"
    assert env.put(f"{url}/0", json={"text": "x", "expected": "not what is there"}).status_code == 409
    assert env.put(f"{url}/9", json={"text": "x"}).status_code == 404
    assert env.put(f"{url}/0", json={"text": "  \n "}).status_code == 422
    assert env.put(f"/api/videos/{vid}/subtitles/fa/cues/0", json={"text": "x"}).status_code == 404
    assert env.put(f"/api/videos/{vid}/subtitles/zz/cues/0", json={"text": "x"}).status_code == 422


# ---- sprites ------------------------------------------------------------
def test_sprite_is_generated_lazily_and_cached(env, vid):
    info = {}
    for _ in range(100):
        info = env.get(f"/api/videos/{vid}/sprite").json()
        if info["status"] != "pending":
            break
        time.sleep(0.1)
    assert info["status"] == "ready" and info["cols"] == 10 and info["tile_w"] == 160 and info["count"] >= 1
    img = env.get(info["url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg" and img.content[:2] == b"\xff\xd8"
    assert env.get("/api/videos/999/sprite").status_code == 404


def test_sprite_failure_is_remembered(env, vid):
    from pardeh.services.sprites import Sprites
    s = Sprites(env.svc.lib, maker=lambda *a: False)
    assert s.info(vid)["status"] == "pending"
    for _ in range(50):
        if s.info(vid)["status"] == "unavailable":
            break
        time.sleep(0.05)
    assert s.info(vid)["status"] == "unavailable"


# ---- continue watching ----------------------------------------------------
def test_continue_watching_orders_by_recent_progress(env, vid, sample_mp4):
    other = env.post("/api/videos/import", json={"path": str(sample_mp4), "title": "Other"}).json()["id"]
    env.post(f"/api/videos/{vid}/position", json={"position": 1})  # barely started: not listed
    assert env.get("/api/continue").json() == []
    with env.svc.db.tx() as c:  # the sample is 2 s long, so make the durations realistic
        c.execute("UPDATE videos SET duration=600")
    env.post(f"/api/videos/{vid}/position", json={"position": 100})
    env.post(f"/api/videos/{other}/position", json={"position": 50})
    with env.svc.db.tx() as c:
        c.execute("UPDATE videos SET position_at=position_at+10 WHERE id=?", (vid,))
    assert [v["title"] for v in env.get("/api/continue").json()] == ["Local", "Other"]
    env.post(f"/api/videos/{vid}/position", json={"position": 595})  # finished: drops off the shelf
    assert [v["title"] for v in env.get("/api/continue").json()] == ["Other"]


def test_migration_4_is_idempotent_and_adds_tables(env):
    from pardeh.adapters.db import Database
    db = Database(env.svc.cfg.db_path)
    db.ensure_schema()
    with db.connect() as c:
        names = {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"vocabulary", "bookmarks", "sub_offsets", "word_cache"} <= names
        assert 4 in {r["version"] for r in c.execute("SELECT version FROM schema_version")}


def test_reveal_opens_the_stored_path_only(env, vid, monkeypatch):
    from pardeh.adapters import shell
    seen = []
    monkeypatch.setattr(shell, "reveal_in_file_manager", lambda p: seen.append(p) or True)
    assert env.post(f"/api/videos/{vid}/reveal").status_code == 204
    assert seen and seen[0].is_file()
    monkeypatch.setattr(shell, "reveal_in_file_manager", lambda p: False)
    assert env.post(f"/api/videos/{vid}/reveal").status_code == 422
    assert env.post("/api/videos/999/reveal").status_code == 404


# ---- watched state --------------------------------------------------------
def _watched_at(env, vid):
    return env.get(f"/api/videos/{vid}").json()["watched_at"]


def test_crossing_ninety_percent_marks_watched_once(env, vid):
    with env.svc.db.tx() as c:
        c.execute("UPDATE videos SET duration=100 WHERE id=?", (vid,))
    for pos in (10, 89.9):
        env.post(f"/api/videos/{vid}/position", json={"position": pos})
        assert _watched_at(env, vid) is None
    env.post(f"/api/videos/{vid}/position", json={"position": 90})
    first = _watched_at(env, vid)
    assert first is not None
    env.post(f"/api/videos/{vid}/position", json={"position": 95})  # later saves keep the first stamp
    assert _watched_at(env, vid) == first


def test_manual_mark_is_idempotent_and_unwatched_sticks_while_the_position_stays_past_the_line(env, vid):
    with env.svc.db.tx() as c:
        c.execute("UPDATE videos SET duration=100, position=95 WHERE id=?", (vid,))
    assert env.put(f"/api/videos/{vid}/watched", json={"watched": True}).status_code == 204
    first = _watched_at(env, vid)
    env.put(f"/api/videos/{vid}/watched", json={"watched": True})
    assert _watched_at(env, vid) == first
    env.put(f"/api/videos/{vid}/watched", json={"watched": False})
    assert _watched_at(env, vid) is None
    env.post(f"/api/videos/{vid}/position", json={"position": 96})  # the player flushing its place must not undo the choice
    assert _watched_at(env, vid) is None
    env.post(f"/api/videos/{vid}/position", json={"position": 5})   # watching again from the start ...
    env.post(f"/api/videos/{vid}/position", json={"position": 91})  # ... and finishing marks it again
    assert _watched_at(env, vid) is not None
    assert env.put("/api/videos/9999/watched", json={"watched": True}).status_code == 404
    assert env.put(f"/api/videos/{vid}/watched", json={"watched": "x"}).status_code == 422
