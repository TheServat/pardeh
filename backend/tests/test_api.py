import time

from .conftest import wait_jobs

YT = "https://www.youtube.com/watch?v=abcdefghijk"


def test_rejects_bad_urls(env):
    for bad in ("file:///etc/passwd", "javascript:1", "x"):
        assert env.post("/api/downloads", json={"url": bad}).status_code == 422


def test_download_video_with_subtitles_and_dedupe(env):
    assert env.post("/api/downloads", json={"url": YT}).status_code == 202
    wait_jobs(env)
    vids = env.get("/api/videos").json()
    assert len(vids) == 1 and vids[0]["playable"] and vids[0]["youtube_id"] == "abcdefghijk"
    kinds = {s["lang"]: s["kind"] for s in vids[0]["subtitles"]}
    assert kinds == {"en": "manual", "fa-yt": "youtube-mt"}
    assert env.stt.calls == 0  # manual English exists: nothing generated
    # again: already downloaded -> skipped
    env.post("/api/downloads", json={"url": YT})
    wait_jobs(env)
    assert env.dl.downloads == ["abcdefghijk"]
    assert env.get(f"/api/videos/{vids[0]['id']}/subtitles/en").text.startswith("WEBVTT")
    assert "00:00:01,000 --> 00:00:02,000" in env.get(f"/api/videos/{vids[0]['id']}/subtitles/fa-yt?format=srt").text


def test_generates_english_when_missing_then_translates(env):
    env.dl.subs = {}
    env.post("/api/downloads", json={"url": YT})
    wait_jobs(env)
    v = env.get("/api/videos").json()[0]
    assert {s["lang"]: s["kind"] for s in v["subtitles"]} == {"en": "generated"}
    assert env.stt.calls == 1
    env.post(f"/api/videos/{v['id']}/subtitles/translate")
    wait_jobs(env)
    fa = env.get(f"/api/videos/{v['id']}/subtitles/fa").text
    assert "fa:Generated one" in fa
    assert env.get(f"/api/videos/{v['id']}").json()["subtitles"][1]["kind"] in ("translated", "generated")


def test_playlist_keeps_order_and_skips_downloaded(env):
    env.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=vid00000002"})
    wait_jobs(env)
    env.post("/api/downloads", json={"url": "https://www.youtube.com/playlist?list=PLabcdefghij"})
    wait_jobs(env)
    pls = env.get("/api/playlists").json()
    assert len(pls) == 1 and pls[0]["count"] == 3
    titles = [v["title"] for v in env.get(f"/api/playlists/{pls[0]['id']}").json()["videos"]]
    assert titles == ["Title vid00000001", "Title vid00000002", "Title vid00000003"]
    assert env.dl.downloads.count("vid00000002") == 1


def test_failed_download_retries_then_fails_and_can_retry(env, monkeypatch):
    monkeypatch.setattr("pardeh.services.jobs.MAX_ATTEMPTS", 1)
    env.dl.fail_download = True
    env.post("/api/downloads", json={"url": YT})
    wait_jobs(env)
    jobs = env.get("/api/jobs").json()
    failed = [j for j in jobs if j["kind"] == "download"][0]
    assert failed["status"] == "failed" and "boom" in failed["message"]
    env.dl.fail_download = False
    env.post(f"/api/jobs/{failed['id']}/retry")
    wait_jobs(env)
    assert env.get("/api/videos").json()[0]["playable"]


def test_cancel_queued_job(env):
    env.svc.queue._stop.set()  # freeze scheduler
    time.sleep(1.2)
    job = env.post("/api/downloads", json={"url": YT}).json()
    assert env.post(f"/api/jobs/{job['id']}/cancel").json()["status"] == "cancelled"


def test_library_organisation_and_search(env):
    env.post("/api/downloads", json={"url": YT})
    wait_jobs(env)
    vid = env.get("/api/videos").json()[0]["id"]
    r = env.patch(f"/api/videos/{vid}", json={"categories": ["Music", "music"], "tags": ["a", "b"], "title": "My clip_100%"})
    assert r.json()["categories"] == ["Music"] and r.json()["tags"] == ["a", "b"]
    assert len(env.get("/api/videos", params={"category": "music"}).json()) == 1
    assert len(env.get("/api/videos", params={"tag": "zzz"}).json()) == 0
    assert len(env.get("/api/videos", params={"q": "clip_100%"}).json()) == 1
    assert len(env.get("/api/videos", params={"q": "%"}).json()) == 1  # wildcard is escaped, literal match
    assert env.get("/api/videos", params={"q": "nomatch"}).json() == []
    assert env.get("/api/categories").json() == [{"name": "Music", "count": 1}]
    pid = env.post("/api/playlists", json={"name": "P", "video_ids": [vid]}).json()["id"]
    assert env.post(f"/api/playlists/{pid}/items", json={"video_id": vid}).status_code == 409
    env.delete(f"/api/videos/{vid}")
    assert env.get(f"/api/videos/{vid}").status_code == 404
    assert env.get(f"/api/playlists/{pid}").json()["videos"] == []


def test_stream_supports_range_and_position(env):
    env.post("/api/downloads", json={"url": YT})
    wait_jobs(env)
    vid = env.get("/api/videos").json()[0]["id"]
    r = env.get(f"/api/videos/{vid}/stream", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    env.post(f"/api/videos/{vid}/position", json={"position": 12.5})
    assert env.get(f"/api/videos/{vid}").json()["position"] == 12.5
    assert env.post(f"/api/videos/{vid}/position", json={"position": -1}).status_code == 422


def test_import_local_and_path_safety(env, sample_mp4, tmp_path):
    r = env.post("/api/videos/import", json={"path": str(sample_mp4), "title": "Local"})
    assert r.status_code == 201
    v = env.get(f"/api/videos/{r.json()['id']}").json()
    assert v["title"] == "Local" and v["playable"] and v["duration"] > 1 and v["has_thumb"]
    assert env.get(f"/api/videos/{v['id']}/thumb").status_code == 200
    for bad in ("relative/video.mp4", str(sample_mp4.parent / ".." / "x.mp4"), str(tmp_path / "missing.mp4"), str(tmp_path)):
        assert env.post("/api/videos/import", json={"path": bad}).status_code == 422
    txt = tmp_path / "a.txt"
    txt.write_text("x")
    assert env.post("/api/videos/import", json={"path": str(txt)}).status_code == 422
    up = env.post("/api/videos/upload", files={"file": ("../../evil.mp4", sample_mp4.read_bytes(), "video/mp4")})
    assert up.status_code == 201
    assert env.post("/api/videos/upload", files={"file": ("a.exe", b"x")}).status_code == 422
    # deleting an in-place import never removes the user's file
    env.delete(f"/api/videos/{v['id']}")
    assert sample_mp4.exists()


def test_subtitle_edit_and_validation(env, sample_mp4):
    vid = env.post("/api/videos/import", json={"path": str(sample_mp4)}).json()["id"]
    assert env.put(f"/api/videos/{vid}/subtitles/fa", json=[{"start": 1, "end": 2, "text": "سلام"}]).status_code == 204
    assert "سلام" in env.get(f"/api/videos/{vid}/subtitles/fa").text
    assert env.put(f"/api/videos/{vid}/subtitles/fa", json=[{"start": 2, "end": 1, "text": "x"}]).status_code == 422
    assert env.get(f"/api/videos/{vid}/subtitles/de").status_code == 422
    assert env.get(f"/api/videos/{vid}/subtitles/en").status_code == 404


def test_settings_secrets_masked_and_validated(env):
    assert env.put("/api/settings/secret", json={"key": "gemini_api_key", "value": "AIza-secret-1234567890"}).status_code == 204
    body = env.get("/api/settings").json()
    assert "AIza-secret" not in str(body) and body["secrets"]["gemini_api_key"].endswith("7890")
    assert env.put("/api/settings/secret", json={"key": "../x", "value": "v"}).status_code == 422
    assert env.put("/api/settings", json={"stt_device": "tpu"}).status_code == 422
    assert env.put("/api/settings", json={"translation_provider": "google"}).json()["settings"]["translation_provider"] == "google"
    assert env.svc.cfg.secrets_path.exists()
    started = env.post("/api/system/update-downloader").json()  # pip mode with the fake: runs in the background, single flight
    assert started["mode"] == "pip" and started["job"]["state"] in ("running", "done")
    env.svc.ytdlp.wait()
    job = env.get("/api/system/downloader").json()["job"]
    assert (job["state"], job["from"], job["to"]) == ("done", "1", "2")
    assert env.get("/api/system").json()["disk_free"] > 0


def test_host_and_origin_guard(env):
    assert env.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    assert env.post("/api/jobs/1/cancel", headers={"Origin": "https://evil.example"}).status_code == 403
    assert env.get("/api/health", headers={"Host": "localhost:8765"}).status_code == 200


def test_queue_recovers_running_jobs_after_restart(env):
    q = env.svc.queue
    with env.svc.db.tx() as c:
        c.execute("INSERT INTO jobs(kind,lane,dedupe_key,status,attempts) VALUES('translate','gpu','k1','running',1)")
        c.execute("INSERT INTO jobs(kind,lane,dedupe_key,status,attempts) VALUES('translate','gpu','k2','running',9)")
    q._recover()
    st = {j["dedupe_key"]: j["status"] for j in q.list()}
    assert st["k1"] == "queued" and st["k2"] == "failed"


def test_unknown_api_path_is_json_404(env, tmp_path):
    assert env.get("/api/nope").status_code in (404, 405)
    assert env.get("/api/nope").headers["content-type"].startswith("application/json")


def test_spa_fallback_never_answers_api(tmp_path, sample_mp4):
    from fastapi.testclient import TestClient
    from pardeh.api.app import create_app
    from pardeh.config import AppConfig
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html>")
    with TestClient(create_app(AppConfig(data_dir=tmp_path / "d", frontend_dist=dist), start_queue=False)) as c:
        assert c.get("/some/page").text.startswith("<!doctype")
        r = c.get("/api/cookies/nonexistent")
        assert r.status_code in (404, 405) and r.headers["content-type"].startswith("application/json")


def test_auto_captions_policy_and_refetch_without_media(env):
    env.dl.subs = {}
    env.post("/api/downloads", json={"url": YT})
    wait_jobs(env)
    vid = env.get("/api/videos").json()[0]["id"]
    assert env.stt.calls == 1 and env.get(f"/api/videos/{vid}").json()["subtitles"][0]["kind"] == "generated"
    # YouTube turns out to have auto captions: re-fetch subtitles only (media is not downloaded again)
    base = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhello<00:00:01.500><c> there</c>\n"
    env.dl.subs = {"en-orig": ("auto", base), "fa": ("auto", base.replace("hello", "سلام"))}
    env.dl.set_auto = True
    assert env.post(f"/api/videos/{vid}/subtitles/fetch").status_code == 202
    wait_jobs(env)
    subs = {s["lang"]: s["kind"] for s in env.get(f"/api/videos/{vid}").json()["subtitles"]}
    assert subs == {"en": "youtube-auto", "fa-yt": "youtube-mt"}
    assert "<" not in env.get(f"/api/videos/{vid}/subtitles/en").text.split("-->")[1]
    assert env.dl.downloads == ["abcdefghijk"]
    assert env.stt.calls == 1  # Whisper is not run again when YouTube provided English
    assert env.post("/api/videos/999/subtitles/fetch").status_code == 404


def test_same_url_twice_creates_one_job_while_active(env):
    env.svc.queue._stop.set()  # freeze the scheduler so the first job stays queued
    time.sleep(1.2)
    r1 = env.post("/api/downloads", json={"url": YT})
    r2 = env.post("/api/downloads", json={"url": YT})
    assert r1.json()["id"] == r2.json()["id"] and len(env.get("/api/jobs").json()) == 1


def test_rescan_recovers_library_from_files(env, sample_mp4):
    root = env.svc.settings.storage_root()
    d = root / "videos" / "abcdefghijk"
    d.mkdir(parents=True)
    import shutil
    shutil.copy(sample_mp4, d / "abcdefghijk.mp4")
    (root / "subs" / "7").mkdir(parents=True)
    (root / "subs" / "7" / "en.vtt").write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhi\n")
    r = env.post("/api/library/rescan").json()
    assert r["videos"] == 1 and r["subtitles"] == 1
    v = env.get("/api/videos").json()[0]
    assert v["youtube_id"] == "abcdefghijk" and v["playable"] and v["subtitles"][0]["lang"] == "en"
    assert env.post("/api/library/rescan").json()["videos"] == 0  # idempotent


def test_database_migrations_are_safe_and_self_healing(tmp_path):
    import sqlite3
    from pardeh.adapters.db import Database
    path = tmp_path / "x.db"
    db = Database(path)
    with db.tx() as c:
        c.execute("INSERT INTO videos(title) VALUES('keep me')")
    Database(path)  # re-init on a live database must not touch data
    assert sqlite3.connect(path).execute("SELECT title FROM videos").fetchone()[0] == "keep me"
    raw = sqlite3.connect(path)               # emulate a replaced/emptied file: every table gone
    for (t,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'cue_fts_%'").fetchall():
        raw.execute(f'DROP TABLE "{t}"')  # dropping the FTS5 virtual table removes its shadow tables (cue_fts_*) too
    raw.commit(); raw.close()
    with db.connect() as c:                    # schema is recreated instead of crashing
        assert c.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
    legacy = tmp_path / "legacy.db"            # pre-versioning database gets a backup before migration
    c = sqlite3.connect(legacy)
    c.executescript("CREATE TABLE videos(id INTEGER PRIMARY KEY, title TEXT); INSERT INTO videos VALUES(1,'old');")
    c.close()
    Database(legacy)
    assert list(tmp_path.glob("legacy.db.bak-*"))
    assert sqlite3.connect(legacy).execute("SELECT title FROM videos").fetchone()[0] == "old"


def test_tests_refuse_real_data_dir():
    import pytest
    from pardeh.api.app import create_app
    from pardeh.config import AppConfig
    from pathlib import Path
    with pytest.raises(RuntimeError):
        create_app(AppConfig(data_dir=Path("C:/Users/nobody/pardeh-data")), start_queue=False)
