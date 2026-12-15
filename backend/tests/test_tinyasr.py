"""tinyasr integration: catalogue entry, gzip install, model choice, helper process handling (with a fake helper) and cues."""
from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from pardeh.adapters import tinyasr as ta
from pardeh.adapters.stt import SttRouter
from pardeh.adapters.tinyasr import TinyasrEngine, attach_joined
from pardeh.domain.errors import Cancelled, EngineFailed, ModelMissing
from pardeh.domain.subtitles import Word
from pardeh.services.localmodels import catalog, selection
from pardeh.services.localmodels.fetch import ChecksumError, gunzip_verified
from pardeh.services.localmodels.hardware import Hardware
from pardeh.services.localmodels.manager import ModelManager, advise

from .test_localmodels import LOCAL, FakeHub, sha

TINY = "tinyasr-en-fa"


# ---- catalogue / manifest validation ------------------------------------------------------------------
def test_tinyasr_entry_is_pinned_and_licensed():
    m = catalog.BY_ID[TINY]
    assert m.role == "stt" and m.engine == "tinyasr" and set(m.languages) == {"fa", "en"}
    assert m.licence == "GPL-3.0-or-later" and m.licence_url.startswith("https://github.com/dkaraush/tinyasr/blob/" + m.revision)
    assert "YODAS" in m.attribution and "CC BY 3.0" in m.attribution  # the attribution is shown before the download
    assert len(m.revision) == 40 and m.source == "github"
    assert {f.name for f in m.files} == {"en-fa.tzf", "silero_vad.onnx"}
    for f in m.files:  # both the downloaded archive and the unpacked file are pinned
        assert f.archive.startswith("models/") and f.archive.endswith(".gz")
        assert len(f.archive_sha256) == 64 and f.archive_size > 0 and len(f.sha256) == 64 and f.size > f.archive_size
        assert m.url(f) == f"https://raw.githubusercontent.com/dkaraush/tinyasr/{m.revision}/{f.archive}"
    assert m.size < 33 * 2**20 and m.disk_size > m.size  # 32 MB download, 37 MB on disk
    assert catalog.get("tinyasr").id == TINY  # short name accepted in the setting
    assert catalog.BY_ID["nava-fa"].optional and not m.optional


def test_download_host_is_allowlisted():
    from pardeh.services.localmodels.fetch import HF_POLICY
    for f in catalog.BY_ID[TINY].files:
        HF_POLICY.check(catalog.BY_ID[TINY].url(f))
    with pytest.raises(Exception):
        HF_POLICY.check("https://raw.githubusercontent.com.evil.example/x")


def test_recommendation_tinyasr_always_fits_nava_is_never_recommended():
    for ram in (2048, 4096, 8192, 0):
        by = {m.id: advise(m, Hardware(ram)) for m in catalog.CATALOG}
        assert by[TINY] == (True, True)
        assert by["nava-fa"][1] is False


# ---- gzip install through the model manager --------------------------------------------------------------
def _gz_spec(unpacked: bytes, extra: bytes = b"vad-bytes"):
    packed, vad = gzip.compress(unpacked), gzip.compress(extra)
    spec = catalog.ModelSpec(
        "gz", "stt", "gz", ("fa", "en"), "gz", "r" * 40,
        (catalog.FileSpec("a.tzf", len(unpacked), sha(unpacked), archive="models/a.tzf.gz", archive_size=len(packed), archive_sha256=sha(packed)),
         catalog.FileSpec("v.onnx", len(extra), sha(extra), archive="models/v.onnx.gz", archive_size=len(vad), archive_sha256=sha(vad))),
        100, "GPL-3.0-or-later", "https://x", "https://x", engine="tinyasr")
    return spec, {"models/a.tzf.gz": packed, "models/v.onnx.gz": vad}


def _manager(tmp_path, hub, spec):
    return ModelManager(tmp_path / "models", (spec,), LOCAL, hardware=lambda: Hardware(8000),
                        url_for=lambda s, f: f"{hub.base}/m/{s.repo}/{f.archive or f.name}", sleep=lambda s: None)


def test_gzipped_model_is_downloaded_unpacked_and_verified(tmp_path):
    hub = FakeHub()
    try:
        data = bytes(range(256)) * 2000
        spec, hub.files = _gz_spec(data)
        hub.files = {f"gz/{k}": v for k, v in hub.files.items()}
        m = _manager(tmp_path, hub, spec)
        m.install("gz"); m.wait("gz", 20)
        assert m.get("gz")["state"] == "installed"
        folder = m.path_of("gz")
        assert (folder / "a.tzf").read_bytes() == data and (folder / "v.onnx").read_bytes() == b"vad-bytes"
        assert not list(folder.glob("*.gz")) and not list(folder.glob("*.unpack"))  # only the unpacked files are kept
        assert m.list()["models"][0]["bytes_total"] == spec.size
    finally:
        hub.close()


def test_corrupt_archive_content_never_becomes_a_model(tmp_path):
    hub = FakeHub()
    try:
        data = bytes(range(256)) * 2000
        spec, files = _gz_spec(data)
        tampered = gzip.compress(bytes(len(data)))  # valid gzip of the right size but other content, with the archive hash
        spec = catalog.ModelSpec(**{**spec.__dict__, "files": (catalog.FileSpec(
            "a.tzf", len(data), sha(data), archive="models/a.tzf.gz", archive_size=len(tampered), archive_sha256=sha(tampered)),)})
        hub.files = {"gz/models/a.tzf.gz": tampered}
        m = _manager(tmp_path, hub, spec)
        m.install("gz"); m.wait("gz", 20)
        st = m.get("gz")
        assert st["state"] == "failed" and st["error"] == "model_checksum" and m.path_of("gz") is None
    finally:
        hub.close()


def test_gunzip_caps_output_and_rejects_garbage(tmp_path):
    bomb = tmp_path / "bomb.gz"
    bomb.write_bytes(gzip.compress(b"\0" * 5_000_000))
    with pytest.raises(ChecksumError):
        gunzip_verified(bomb, tmp_path / "out", 1000, "0" * 64, threading.Event())  # larger than pinned: stopped, nothing left
    assert not (tmp_path / "out").exists() and not list(tmp_path.glob("*.unpack"))
    junk = tmp_path / "junk.gz"
    junk.write_bytes(b"not gzip")
    with pytest.raises(ChecksumError):
        gunzip_verified(junk, tmp_path / "out", 8, "0" * 64, threading.Event())
    cancelled = threading.Event(); cancelled.set()
    with pytest.raises(Cancelled):
        gunzip_verified(bomb, tmp_path / "out", 5_000_000, "0" * 64, cancelled)


# ---- automatic choice ---------------------------------------------------------------------------------------
ALL = {TINY, "nava-fa", "whisper-large-v3-turbo", "whisper-small"}


def test_persian_uses_tinyasr_by_default():
    assert selection.auto_stt("fa", {TINY, "whisper-large-v3-turbo"}) == TINY
    assert selection.auto_stt("fa", {TINY}) == TINY
    assert selection.auto_stt("fa", {"whisper-large-v3-turbo"}) == "whisper-large-v3-turbo"  # not installed yet: nothing breaks


def test_tinyasr_wins_for_persian_whenever_installed_nava_only_when_pinned():
    assert selection.auto_stt("fa", ALL) == TINY and selection.auto_stt("fa", ALL, weak=True) == TINY
    assert selection.auto_stt("fa", {TINY, "nava-fa"}) == TINY
    assert selection.explicit_stt("nava-fa", ALL) == "nava-fa"        # pinned in Settings: used as is
    assert selection.auto_stt("fa", {"nava-fa", "whisper-small"}) == "nava-fa"  # existing install without tinyasr keeps working
    assert selection.auto_stt("fa", {"nava-fa"}) == "nava-fa"


def test_english_keeps_whisper_and_falls_back_to_tinyasr():
    assert selection.auto_stt("en", ALL) == "whisper-large-v3-turbo"
    assert selection.auto_stt("en", {TINY, "whisper-small"}) == "whisper-small"
    assert selection.auto_stt("en", {TINY, "whisper-small"}, weak=True) == TINY  # weak hardware: the light model
    assert selection.auto_stt("en", {TINY}) == TINY  # no Whisper installed
    with pytest.raises(ModelMissing) as e:
        selection.auto_stt("en", {"nava-fa"})
    assert e.value.model_id == "whisper-large-v3-turbo"


def test_unknown_language_detects_with_whisper_or_lets_tinyasr_pick():
    assert selection.auto_stt(None, ALL) == "whisper-large-v3-turbo"          # caller detects, then asks again
    assert selection.auto_stt(None, {TINY}) == TINY                           # mixed or unknown: per sentence, Persian or English
    assert selection.auto_stt(None, ALL, weak=True) == TINY
    assert selection.auto_stt("de", ALL) == "whisper-large-v3-turbo"          # other languages: Whisper


def test_nothing_installed_offers_the_light_persian_model_for_persian():
    with pytest.raises(ModelMissing) as e:
        selection.auto_stt("fa", set())
    assert e.value.model_id == TINY


def test_weakness_follows_ram_and_avx2():
    assert selection.is_weak(Hardware(4096)) and selection.is_weak(Hardware(16000, avx2=False))
    assert not selection.is_weak(Hardware(16000, avx2=True)) and not selection.is_weak(Hardware(16000)) and not selection.is_weak(Hardware(0))


def test_old_settings_migrate_safely():
    from pardeh.services.settings import Settings
    assert Settings(stt_model="large-v3-turbo").stt_model == "auto"
    assert Settings().stt_model == "auto"
    assert selection.explicit_stt("tinyasr", {TINY}) == TINY


# ---- router -------------------------------------------------------------------------------------------------
class _Models:
    def __init__(self, installed): self.installed = list(installed)
    def path_of(self, mid): return Path("/x") / mid if mid in self.installed else None
    def installed_ids(self): return list(self.installed)


class _Tiny:
    def __init__(self): self.calls = []
    def transcribe_with_language(self, audio, language, progress, cancel): self.calls.append(language); return [], language


def _router(setting, installed, hw=Hardware(16000, avx2=True), detect="fa"):
    r = SttRouter(setting, "cpu", "int8", _Models(installed), hardware=lambda: hw, tiny=_Tiny())
    r.whisper.detect = lambda audio, mid: detect
    return r


def test_router_plans():
    assert _router("auto", [TINY]).plan(Path("a"), None) == ("tinyasr", None)
    assert _router("auto", [TINY, "whisper-large-v3-turbo"], detect="fa").plan(Path("a"), None) == ("tinyasr", "fa")
    assert _router("auto", [TINY, "whisper-large-v3-turbo"], detect="en").plan(Path("a"), None) == ("whisper", "en")
    assert _router("auto", [TINY, "whisper-large-v3-turbo"]).plan(Path("a"), "fa") == ("tinyasr", "fa")
    assert _router("auto", [TINY, "whisper-large-v3-turbo"]).plan(Path("a"), "en") == ("whisper", "en")
    assert _router("auto", [TINY, "whisper-large-v3-turbo"], hw=Hardware(4096)).plan(Path("a"), "en") == ("tinyasr", "en")
    assert _router("auto", ["whisper-large-v3-turbo"]).plan(Path("a"), "fa") == ("whisper", "fa")   # tinyasr not installed: as before
    assert _router(TINY, [TINY, "whisper-small"]).plan(Path("a"), "en") == ("tinyasr", "en")
    assert _router("whisper-small", [TINY, "whisper-small"]).plan(Path("a"), "fa") == ("whisper", "fa")


def test_router_pinned_missing_model_asks_to_install():
    with pytest.raises(ModelMissing) as e:
        _router(TINY, ["whisper-small"]).plan(Path("a"), "fa")
    assert e.value.model_id == TINY


def test_router_passes_only_supported_languages_to_the_helper():
    r = _router("auto", [TINY])
    r.transcribe(Path("a"), "de", lambda *_: None, threading.Event())
    r.transcribe(Path("a"), "fa", lambda *_: None, threading.Event())
    assert r.tiny.calls == [None, "fa"]


# ---- words -> cues ------------------------------------------------------------------------------------------
def test_joined_words_are_glued_and_keep_timing():
    ws = attach_joined([{"s": 0, "e": 0.4, "t": "你", "j": False}, {"s": 0.4, "e": 0.8, "t": "好", "j": True},
                        {"s": 1.0, "e": 1.2, "t": "  ", "j": False}, {"s": 1.2, "e": 1.5, "t": "hi", "j": False}])
    assert ws == [Word(0, 0.8, "你好"), Word(1.2, 1.5, "hi")]


def test_words_become_readable_two_line_cues_with_exact_times():
    from pardeh.domain.subtitles import segment_words
    text = "در حالی که هنوز کسی نمی‌داند چه کسی آن را نوشته اما معروف است که این سند بزرگ خطی در اوایل عمر خود برای نگهداری آویزان شده بود."
    ws = [Word(i * 0.4, i * 0.4 + 0.3, w) for i, w in enumerate(text.split())]
    cues = segment_words(ws)
    assert cues[0].start == 0 and cues[-1].end == pytest.approx(ws[-1].end)
    assert all(len(line) <= 42 for c in cues for line in c.text.split("\n")) and all(c.text.count("\n") <= 1 for c in cues)
    assert " ".join(c.text.replace("\n", " ") for c in cues) == text
    assert all(a.end <= b.start + 1e-9 for a, b in zip(cues, cues[1:]))


# ---- helper process (fake binary) ---------------------------------------------------------------------------
def fake_helper(tmp_path, body: str) -> list[str]:
    script = tmp_path / "fake_helper.py"
    script.write_text("import sys, json, time\nargs = sys.argv[1:]\n"
                      "def out(o): sys.stdout.write(json.dumps(o) + '\\n'); sys.stdout.flush()\n" + textwrap.dedent(body), "utf-8")
    return [sys.executable, str(script)]


def engine(tmp_path, body, **kw) -> TinyasrEngine:
    model = tmp_path / "model"
    model.mkdir(exist_ok=True)
    e = TinyasrEngine(lambda: model, command=fake_helper(tmp_path, body), threads=1, **kw)
    e._to_wav = staticmethod(lambda audio, wav, cancel: wav.write_bytes(b"RIFF"))  # no ffmpeg needed for these tests
    return e


GOOD = textwrap.dedent("""
    out({"type": "ready", "langs": ["en", "fa"], "duration": 10.0, "load_s": 0.1})
    out({"type": "segment", "lang": "fa", "start": 0.5, "end": 2.0, "text": "سلام دنیا.",
         "words": [{"s": 0.5, "e": 1.0, "t": "سلام", "j": False}, {"s": 1.2, "e": 2.0, "t": "دنیا.", "j": False}]})
    out({"type": "progress", "position": 5.0, "duration": 10.0})
    out({"type": "segment", "lang": "en", "start": 5.5, "end": 6.5, "text": "Hello.", "words": [{"s": 5.5, "e": 6.5, "t": "Hello.", "j": False}]})
    out({"type": "progress", "position": 10.0, "duration": 10.0})
    out({"type": "done", "segments": 2, "words": 3, "elapsed_s": 0.1})
""")


def test_helper_success_reports_progress_and_builds_cues(tmp_path):
    seen = []
    e = engine(tmp_path, GOOD)
    cues = e.transcribe(tmp_path / "a.mp4", "fa", lambda p, m: seen.append(round(p, 2)), threading.Event())
    assert [c.text for c in cues] == ["سلام دنیا.", "Hello."] and cues[0].start == 0.5 and cues[1].end == 6.5
    assert seen == [0.0, 0.5, 1.0]


def test_helper_arguments_are_a_fixed_list_with_validated_values(tmp_path):
    body = GOOD.replace('out({"type": "ready"', 'open(sys.argv[0] + ".args", "w").write(json.dumps(args))\nout({"type": "ready"', 1)
    e = engine(tmp_path, body)
    e.transcribe(tmp_path / "a; rm -rf x.mp4", "xx", lambda *_: None, threading.Event())  # odd names and languages stay data
    args = json.loads((tmp_path / "fake_helper.py.args").read_text())
    assert args[args.index("--lang") + 1] == "auto" and args[args.index("--beam") + 1] == "4"
    assert args[args.index("--model") + 1].endswith("en-fa.tzf") and args[args.index("--vad") + 1].endswith("silero_vad.onnx")
    assert args[args.index("--audio") + 1].endswith("audio.wav") and "rm" not in " ".join(args)


def test_crash_without_done_is_an_error_and_returns_nothing(tmp_path):
    e = engine(tmp_path, GOOD.replace('out({"type": "done"', 'sys.stderr.write("panic: boom\\n"); sys.exit(101)\nout({"type": "done"'))
    with pytest.raises(EngineFailed) as err:
        e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert err.value.code == "engine_crashed" and "101" in str(err.value) and "panic: boom" in str(err.value)


def test_truncated_stream_with_exit_zero_is_still_a_failure(tmp_path):
    e = engine(tmp_path, GOOD.replace('out({"type": "done", "segments": 2, "words": 3, "elapsed_s": 0.1})', "pass"))
    with pytest.raises(EngineFailed) as err:
        e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert err.value.code == "engine_crashed"


def test_helper_error_message_is_reported(tmp_path):
    e = engine(tmp_path, 'out({"type": "error", "code": "bad_model", "message": "model is not a usable file"})\nsys.exit(2)\n')
    with pytest.raises(EngineFailed) as err:
        e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert err.value.code == "engine_failed" and "bad_model" in str(err.value) and "usable" in str(err.value)


def test_stray_output_is_ignored(tmp_path):
    e = engine(tmp_path, 'print("warning: something")\nprint("[1,2]")\n' + GOOD)
    assert len(e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())) == 2


def test_stalled_helper_is_killed(tmp_path):
    e = engine(tmp_path, 'out({"type": "ready", "duration": 10.0})\ntime.sleep(60)\n', stall_s=0.6)
    t0 = time.monotonic()
    with pytest.raises(EngineFailed) as err:
        e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert err.value.code == "engine_timeout" and time.monotonic() - t0 < 15


def test_helper_that_never_starts_is_killed(tmp_path):
    e = engine(tmp_path, "time.sleep(60)\n", start_s=0.6)
    with pytest.raises(EngineFailed) as err:
        e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert err.value.code == "engine_timeout"


def test_cancel_kills_the_process_and_saves_nothing(tmp_path):
    pidfile = tmp_path / "pid"
    body = f'open({str(pidfile)!r}, "w").write(str(__import__("os").getpid()))\nout({{"type": "ready", "duration": 10.0}})\ntime.sleep(60)\n'
    e = engine(tmp_path, body)
    cancel = threading.Event()
    threading.Timer(1.0, cancel.set).start()
    with pytest.raises(Cancelled):
        e.transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, cancel)
    pid = int(pidfile.read_text())
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and _alive(pid):
        time.sleep(0.1)
    assert not _alive(pid)


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def test_missing_model_and_missing_binary_are_clear_errors(tmp_path, monkeypatch):
    with pytest.raises(ModelMissing) as e:
        TinyasrEngine(lambda: None, command=["x"]).transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert e.value.model_id == TINY
    monkeypatch.setattr(ta, "find_binary", lambda: None)
    with pytest.raises(EngineFailed) as err:
        TinyasrEngine(lambda: tmp_path).transcribe(tmp_path / "a.mp4", "fa", lambda *_: None, threading.Event())
    assert err.value.code == "engine_missing"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_audio_is_converted_with_ffmpeg_before_the_helper_runs(tmp_path, sample_mp4):
    body = "p = args[args.index('--audio') + 1]\nd = open(p, 'rb').read()\nassert d[:4] == b'RIFF' and d[8:12] == b'WAVE', d[:12]\n" + GOOD
    model = tmp_path / "m"; model.mkdir()
    e = TinyasrEngine(lambda: model, command=fake_helper(tmp_path, body), threads=1)
    assert len(e.transcribe(sample_mp4, "fa", lambda *_: None, threading.Event())) == 2


def test_cpu_report_is_cached_and_tolerates_a_missing_helper(monkeypatch):
    ta.cpu_features.cache_clear()
    monkeypatch.setattr(ta, "find_binary", lambda: None)
    assert ta.cpu_features() == {}
    ta.cpu_features.cache_clear()


# ---- the real helper and model (skipped when they are not on this machine) ------------------------------------
def _real_setup():
    exe = ta.find_binary()
    folder = Path(os.environ.get("OLY_TINYASR_MODEL_DIR", ""))
    clip = os.environ.get("OLY_TINYASR_CLIP", "")
    if exe is None or not (folder / ta.MODEL_FILE).is_file() or not clip or not Path(clip).is_file():
        pytest.skip("needs OLY_TINYASR (helper), OLY_TINYASR_MODEL_DIR (model folder) and OLY_TINYASR_CLIP (audio) - not available in CI")
    return folder, Path(clip)


def test_real_helper_transcribes_persian():
    folder, clip = _real_setup()
    cues = TinyasrEngine(lambda: folder, threads=2).transcribe(clip, "fa", lambda *_: None, threading.Event())
    assert cues and any("؀" <= ch <= "ۿ" for c in cues for ch in c.text)
    assert all(a.end <= b.start + 1e-6 for a, b in zip(cues, cues[1:]))


# ---- the track a transcript is filed under --------------------------------------------------------------------
def test_transcript_language_is_the_one_most_words_were_spoken_in():
    from pardeh.adapters.tinyasr import Transcript
    assert Transcript([], ["fa", "en", "fa"], [3, 20, 4]).language() == "en"
    assert Transcript([], ["fa", "fa"], None).language() == "fa" and Transcript([], [], []).language() is None


def test_helper_reports_the_spoken_language(tmp_path):
    e = engine(tmp_path, GOOD)
    cues, lang = e.transcribe_with_language(tmp_path / "a.mp4", None, lambda *_: None, threading.Event())
    assert len(cues) == 2 and lang == "fa"  # two words of Persian against one of English


class _SpokenStt:
    """Engine stub that knows the spoken language, like the real router."""
    def __init__(self, lang): self.lang, self.calls = lang, 0
    def transcribe(self, *a): return self.transcribe_with_language(*a)[0]
    def transcribe_with_language(self, audio, language, progress, cancel):
        from pardeh.domain.subtitles import Cue
        self.calls += 1
        return [Cue(0.0, 1.0, "text one"), Cue(1.0, 2.0, "text two")], self.lang


def _app(tmp_path, sample_mp4, stt, subs=None):
    from fastapi.testclient import TestClient
    from pardeh.api.app import create_app
    from pardeh.config import AppConfig
    from .conftest import FakeDownloader, FakeTranslator
    dl = FakeDownloader(sample_mp4)
    dl.subs = subs or {}
    return TestClient(create_app(AppConfig(data_dir=tmp_path / "data"), dl, lambda: stt, lambda: FakeTranslator()), headers={"X-Oly-Client": "t"})


def _tracks(c):
    vid = c.get("/api/videos").json()[0]["id"]
    return vid, {s["lang"]: s["kind"] for s in c.get(f"/api/videos/{vid}").json()["subtitles"]}


YT = "https://www.youtube.com/watch?v=abcdefghijk"


@pytest.mark.parametrize("spoken,track", [("fa", "fa"), ("en", "en"), (None, "en"), ("de", "en")])
def test_generated_transcript_is_filed_under_the_spoken_language(tmp_path, sample_mp4, spoken, track):
    from .conftest import wait_jobs
    with _app(tmp_path, sample_mp4, _SpokenStt(spoken)) as c:
        c.post("/api/downloads", json={"url": YT}); wait_jobs(c)
        _, tracks = _tracks(c)
        assert tracks == {track: "generated"}


def test_persian_speech_is_not_translated_to_persian(tmp_path, sample_mp4):
    from .conftest import wait_jobs
    stt = _SpokenStt("fa")
    with _app(tmp_path, sample_mp4, stt) as c:
        c.post("/api/downloads", json={"url": YT}); wait_jobs(c)
        vid, _ = _tracks(c)
        assert c.post(f"/api/videos/{vid}/subtitles/translate").status_code == 202
        jobs = wait_jobs(c)
        assert all(j["status"] == "done" for j in jobs)
        assert _tracks(c)[1] == {"fa": "generated"} and stt.calls == 1  # no en->fa pass, no second recognition


def test_translate_on_a_video_without_subtitles_detects_persian_and_stops(tmp_path, sample_mp4):
    from .conftest import wait_jobs
    stt = _SpokenStt("fa")
    with _app(tmp_path, sample_mp4, stt, subs=None) as c:
        c.post("/api/downloads", json={"url": YT}); wait_jobs(c)
        vid, _ = _tracks(c)
        assert c.delete(f"/api/videos/{vid}/subtitles/fa").status_code == 204 and _tracks(c)[1] == {}
        c.post(f"/api/videos/{vid}/subtitles/translate"); jobs = wait_jobs(c)
        assert all(j["status"] == "done" for j in jobs) and _tracks(c)[1] == {"fa": "generated"}


def test_a_manual_persian_track_is_never_replaced_by_a_guess(tmp_path, sample_mp4):
    from .conftest import wait_jobs
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nسلام\n"
    with _app(tmp_path, sample_mp4, _SpokenStt("fa"), subs={"fa": ("manual", vtt)}) as c:
        c.post("/api/downloads", json={"url": YT}); wait_jobs(c)
        vid, tracks = _tracks(c)
        assert tracks.get("fa") == "manual"
        c.post(f"/api/videos/{vid}/subtitles/generate"); wait_jobs(c)
        assert _tracks(c)[1].get("fa") == "manual"
        assert "سلام" in c.get(f"/api/videos/{vid}/subtitles/fa").text
