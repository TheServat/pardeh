"""Anki export, one-time download links and the shared ffmpeg runner."""
from __future__ import annotations

import threading
import time
import zipfile

import pytest

from pardeh.adapters.ffrun import MediaError, run_ffmpeg
from pardeh.domain.errors import Cancelled
from pardeh.domain.subtitles import Cue
from pardeh.services import anki as anki_mod
from pardeh.services.anki import cue_bounds
from pardeh.services.export_files import safe_name
from .conftest import wait_jobs
from .test_learning import vid  # noqa: F401  (fixture)


def test_cue_bounds_prefers_the_cue_of_the_sentence():
    cues = [Cue(0, 2, "Hello there"), Cue(2, 4, "How are you")]
    assert cue_bounds(cues, 2.1, "How are you") == (2, 4)
    assert cue_bounds(cues, 0.0, "Hello there") == (0, 2)
    assert cue_bounds(cues, 30, "x") == (30, 34)
    assert cue_bounds([], 5, "x") == (5, 9)


def test_safe_name_has_no_separators():
    assert safe_name('..\\a/b:c*?"<>|.mp4 ') == "a b c .mp4"
    assert safe_name("   ") == "pardeh"


def test_ffmpeg_runner_times_out_cancels_and_reports_errors(sample_mp4, tmp_path):
    with pytest.raises(MediaError):
        run_ffmpeg(["-i", str(tmp_path / "missing.mp4"), str(tmp_path / "o.mp3")], 20)
    ev = threading.Event(); ev.set()
    with pytest.raises(Cancelled):
        run_ffmpeg(["-f", "lavfi", "-i", "sine=duration=60", str(tmp_path / "long.wav")], 60, ev)
    with pytest.raises(MediaError, match="timed out"):
        run_ffmpeg(["-re", "-f", "lavfi", "-i", "sine=duration=600", str(tmp_path / "long2.wav")], 0.0)  # -re: real time, never finishes first


def _words(env, vid):  # noqa: F811
    for w, at in (("hello", 0.0), ("there", 0.5)):
        env.post("/api/vocabulary", json={"word": w, "meaning": "سلام", "sentence": "Hello there", "sentence_fa": "درود", "video_id": vid, "at": at})


def test_anki_export_makes_apkg_with_audio_and_image_and_a_one_time_link(env, vid):  # noqa: F811
    assert env.post("/api/exports/anki").status_code == 202
    job = wait_jobs(env)[-1]
    assert job["status"] == "failed" and "No saved words" in job["message"]
    _words(env, vid)
    env.post("/api/exports/anki")
    assert wait_jobs(env)[0]["status"] == "done"
    root = env.svc.settings.storage_root() / "exports"
    assert [p.name for p in root.iterdir()] == ["anki.apkg"]  # no temporary folders left behind
    url = env.get("/api/exports/link", params={"kind": "anki"}).json()["url"]
    r = env.get(url)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    z = zipfile.ZipFile(__import__("io").BytesIO(r.content))
    names = z.namelist()
    assert "collection.anki2" in names and "media" in names
    media = __import__("json").loads(z.read("media"))
    assert sorted(v.rsplit(".", 1)[1] for v in media.values()) == ["jpg", "jpg", "mp3", "mp3"]
    assert env.get(url).status_code == 404                  # one-time
    assert not list(root.iterdir())                          # file removed after the download
    assert env.get("/api/exports/link", params={"kind": "anki"}).status_code == 404
    assert env.get("/api/exports/link", params={"kind": "zip"}).status_code == 422


def test_anki_export_falls_back_to_tsv_and_media_zip(env, vid, monkeypatch):  # noqa: F811
    monkeypatch.setattr(anki_mod, "genanki", None)
    _words(env, vid)
    env.post("/api/exports/anki")
    wait_jobs(env)
    r = env.get(env.get("/api/exports/link", params={"kind": "anki"}).json()["url"])
    z = zipfile.ZipFile(__import__("io").BytesIO(r.content))
    assert z.read("cards.tsv").decode("utf-8").splitlines()[0].split("\t")[:4] == ["hello", "سلام", "Hello there", "درود"]
    assert any(n.startswith("media/") and n.endswith(".mp3") for n in z.namelist())


def test_export_is_deduplicated_while_running(env, vid):  # noqa: F811
    _words(env, vid)
    a = env.post("/api/exports/anki").json()
    b = env.post("/api/exports/anki").json()
    assert a["id"] == b["id"]
    wait_jobs(env)


def test_tokens_cannot_point_outside_the_storage_root(env, tmp_path):
    outside = tmp_path / "secret.txt"; outside.write_text("x")
    from pardeh.services.export_files import ExportFiles
    from pardeh.domain.errors import NotFound
    with pytest.raises(NotFound):
        ExportFiles(env.svc.settings.storage_root).issue(outside, "x", False)
    assert env.get("/api/files/not-a-token").status_code == 404


def test_mp3_export_is_cached_and_downloadable_repeatedly(env, vid):  # noqa: F811
    assert env.get("/api/exports/link", params={"kind": "mp3", "video_id": vid}).status_code == 404
    assert env.get("/api/exports/link", params={"kind": "mp3"}).status_code == 422
    assert env.post(f"/api/videos/{vid}/export/mp3").status_code == 202
    wait_jobs(env)
    mp3 = env.svc.settings.storage_root() / "audio" / f"{vid}.mp3"
    assert mp3.is_file() and mp3.read_bytes()[:3] in (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
    first = mp3.stat().st_mtime_ns
    env.post(f"/api/videos/{vid}/export/mp3")
    wait_jobs(env)
    assert mp3.stat().st_mtime_ns == first  # the second run found the cache
    for _ in range(2):  # a cached file is not deleted by its download link
        r = env.get(env.get("/api/exports/link", params={"kind": "mp3", "video_id": vid}).json()["url"])
        assert r.status_code == 200 and "Local.mp3" in r.headers["content-disposition"]
    assert not list(mp3.parent.glob("*.part.mp3"))
    assert env.post("/api/videos/999/export/mp3").status_code == 404


# ---- subtitle download and MKV export -------------------------------------------------
import io  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402

from pardeh.domain.subtitles import shift_cues  # noqa: E402


def test_shift_cues_clamps_and_drops_cues_before_the_start():
    cues = [Cue(0, 1, "a"), Cue(2, 3, "b")]
    assert shift_cues(cues, 0) == cues
    assert shift_cues(cues, -1.5) == [Cue(0.5, 1.5, "b")]                       # "a" ended before the start: dropped
    assert shift_cues([Cue(0.5, 2, "c")], -1) == [Cue(0, 1, "c")]               # clamped at zero
    assert shift_cues(cues, 0.5) == [Cue(0.5, 1.5, "a"), Cue(2.5, 3.5, "b")]


def test_subtitle_link_downloads_srt_and_vtt_once_with_optional_offset(env, vid):  # noqa: F811
    env.put(f"/api/videos/{vid}/offsets/en", json={"offset": 1.5})
    url = env.get("/api/exports/link", params={"kind": "srt", "video_id": vid, "lang": "en"}).json()["url"]
    r = env.get(url)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and ".en.srt" in r.headers["content-disposition"]
    assert "00:00:00,000 --> 00:00:01,000" in r.content.decode("utf-8-sig")        # offset not applied by default
    assert env.get(url).status_code == 404                                           # one-time
    url = env.get("/api/exports/link", params={"kind": "vtt", "video_id": vid, "lang": "en", "offset": "true"}).json()["url"]
    text = env.get(url).content.decode("utf-8")
    assert text.startswith("WEBVTT") and "00:00:01.500 --> 00:00:02.500" in text      # synced
    assert not list((env.svc.settings.storage_root() / "exports").iterdir())           # files removed after download
    for bad in ({"kind": "srt", "video_id": vid, "lang": "xx"}, {"kind": "srt", "lang": "en"}):
        assert env.get("/api/exports/link", params=bad).status_code == 422
    assert env.get("/api/exports/link", params={"kind": "srt", "video_id": vid, "lang": "fa"}).status_code == 404  # no such track
    assert env.get("/api/exports/link", params={"kind": "srt", "video_id": 999, "lang": "en"}).status_code == 404


def _streams(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)], capture_output=True, check=True).stdout
    return json.loads(out)["streams"]


def test_mkv_export_copies_streams_and_embeds_tagged_subtitles(env, vid, tmp_path):  # noqa: F811
    env.svc.lib.save_subtitle(vid, "fa", "translated", [Cue(0, 1, "سلام")])
    assert env.post(f"/api/videos/{vid}/export/mkv").status_code == 202
    env.post(f"/api/videos/{vid}/export/mkv")  # double click: same dedupe key
    jobs = wait_jobs(env)
    assert [j["status"] for j in jobs] == ["done"] and jobs[0]["lane"] == "media"
    root = env.svc.settings.storage_root() / "exports"
    assert [p.name for p in root.iterdir()] == [f"mkv-{vid}.mkv"]   # no .part file or work folder left
    url = env.get("/api/exports/link", params={"kind": "mkv", "video_id": vid}).json()["url"]
    out = tmp_path / "out.mkv"
    out.write_bytes(env.get(url).content)
    st = _streams(out)
    assert [s["codec_type"] for s in st].count("video") == 1 and [s["codec_type"] for s in st].count("subtitle") == 2
    assert st[0]["codec_name"] == "mpeg4" or st[0]["codec_name"] == "h264"
    subs = [s for s in st if s["codec_type"] == "subtitle"]
    assert [(s["tags"]["language"], s["tags"]["title"]) for s in subs] == [("fas", "فارسی"), ("eng", "English")]
    assert env.get(url).status_code == 404 and not list(root.iterdir())


def test_mkv_export_needs_subtitles_and_a_ready_video(env, sample_mp4):
    v = env.post("/api/videos/import", json={"path": str(sample_mp4), "title": "No subs"}).json()["id"]
    assert env.post(f"/api/videos/{v}/export/mkv").status_code == 422
    assert env.post("/api/videos/9999/export/mkv").status_code == 404


def test_mkv_cancel_leaves_no_files(env, vid, monkeypatch):  # noqa: F811
    from pardeh.services import mkv_export

    def slow(args, timeout, cancel=None, duration=0.0, progress=None):
        for _ in range(100):
            if cancel.is_set():
                raise Cancelled()
            time.sleep(0.05)
    monkeypatch.setattr(mkv_export, "run_ffmpeg", slow)
    job = env.post(f"/api/videos/{vid}/export/mkv").json()
    time.sleep(0.4)
    env.post(f"/api/jobs/{job['id']}/cancel")
    assert wait_jobs(env)[0]["status"] == "cancelled"
    assert not list((env.svc.settings.storage_root() / "exports").iterdir())


def test_path_guard_rejects_targets_outside_the_storage_root(env, tmp_path):
    from pardeh.domain.errors import Invalid
    with pytest.raises(Invalid):
        env.svc.settings.storage_root()  # exists
        from pardeh.services.export_files import ExportFiles
        ExportFiles(env.svc.settings.storage_root).inside(tmp_path / "elsewhere.mkv")
