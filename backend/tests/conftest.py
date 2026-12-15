from __future__ import annotations

import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pardeh.adapters.ytdlp import DownloadResult, Downloader, Entry, Probe
from pardeh.api.app import create_app
from pardeh.config import AppConfig
from pardeh.domain.subtitles import Cue


@pytest.fixture(autouse=True)
def _never_real_data(monkeypatch):
    monkeypatch.delenv("PARDEH_DATA", raising=False)
    monkeypatch.delenv("OLY_DATA", raising=False)


@pytest.fixture(autouse=True)
def _csrf_header(monkeypatch):
    """The web app sends X-Oly-Client on every request (the engine demands it on writes); test clients do the same.
    A test that wants to act like a foreign page passes headers={"X-Oly-Client": ""}."""
    orig = TestClient.__init__

    def init(self, *args, headers=None, **kwargs):
        orig(self, *args, headers={"X-Oly-Client": "test", **(headers or {})}, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", init)


@pytest.fixture(scope="session")
def sample_mp4(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("sample") / "sample.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", str(out)], check=True)
    return out


class FakeDownloader(Downloader):
    def __init__(self, sample: Path) -> None:
        self.sample = sample
        self.downloads: list[str] = []
        self.subs: dict[str, tuple[str, str]] = {"en": ("manual", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello there\n"),
                                                 "fa": ("auto", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nسلام\n")}
        self.fail_download = False
        self.needs_cookies = False

    def probe(self, url: str, max_height: int) -> Probe:
        if self.needs_cookies:
            from pardeh.domain.errors import NeedsCookies
            raise NeedsCookies("needs_cookies")
        if "playlist" in url:
            return Probe("playlist", "PL1", "My list", url,
                         entries=[Entry(f"vid{i:08d}", f"Video {i}", f"https://www.youtube.com/watch?v=vid{i:08d}") for i in (1, 2, 3)])
        vid = url.split("v=")[-1][:11]
        return Probe("video", vid, f"Title {vid}", url, 2.0, manual_subs=[l for l, (k, _) in self.subs.items() if k == "manual"],
                     auto_subs=[l for l, (k, _) in self.subs.items() if k == "auto"], est_bytes=1000, channel="Test Channel")

    def download(self, url, dest, max_height, progress, cancel):
        if self.fail_download:
            raise RuntimeError("boom")
        vid = url.split("v=")[-1][:11]
        self.downloads.append(vid)
        dest.mkdir(parents=True, exist_ok=True)
        f = dest / f"{vid}.mp4"
        shutil.copy(self.sample, f)
        progress(0.5, "half")
        return DownloadResult(f, None, f"Title {vid}", 2.0)

    def fetch_subtitles(self, url, dest, langs, probe):
        out = {}
        for lang in langs:
            if lang in self.subs:
                kind, text = self.subs[lang]
                p = dest / f"{probe.id}.{lang}.vtt"
                p.write_text(text, "utf-8")
                out[lang] = (kind, p)
        return out

    def set_cookies(self, browser, file):
        pass

    def update(self):
        return {"before": "1", "after": "2"}

    def version(self):
        return "test"


class FakeStt:
    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, audio, language, progress, cancel):
        self.calls += 1
        return [Cue(0.0, 1.0, "Generated one"), Cue(1.0, 2.0, "Generated two")]


class FakeTranslator:
    def translate(self, lines, before, after, src, dst):
        import re
        out = []
        for l in lines:  # keep "n. " numbering used by the sentence packer
            m = re.match(r"^(\d+\. )(.*)$", l)
            out.append(f"{m.group(1)}fa:{m.group(2)}" if m else f"fa:{l}")
        return out


@pytest.fixture
def env(tmp_path, sample_mp4):
    cfg = AppConfig(data_dir=tmp_path / "data")
    dl, stt = FakeDownloader(sample_mp4), FakeStt()
    app = create_app(cfg, dl, lambda: stt, lambda: FakeTranslator())
    with TestClient(app) as client:
        client.dl, client.stt, client.svc = dl, stt, app.state.svc
        yield client


def wait_jobs(client, timeout: float = 20.0) -> list[dict]:
    """Block until no job is queued or running."""
    end = time.time() + timeout
    while time.time() < end:
        jobs = client.get("/api/jobs").json()
        if jobs and all(j["status"] not in ("queued", "running") for j in jobs):
            return jobs
        time.sleep(0.1)
    raise AssertionError(f"jobs did not finish: {client.get('/api/jobs').json()}")
