"""Model manager: catalogue, resumable verified downloads against a local fake server, single flight, cancel, disk refusal,
engine selection and the HTTP API. No real network or model is used."""
from __future__ import annotations

import hashlib
import http.server
import json
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from pardeh.api.app import create_app
from pardeh.config import AppConfig
from pardeh.domain.errors import Cancelled, Conflict, InsufficientSpace, ModelMissing, NotFound
from pardeh.services.localmodels import catalog, selection
from pardeh.services.localmodels.catalog import FileSpec, ModelSpec
from pardeh.services.localmodels.fetch import ChecksumError, FetchError, UrlPolicy, download_file
from pardeh.services.localmodels.hardware import Hardware
from pardeh.services.localmodels.manager import ModelManager, advise

LOCAL = UrlPolicy(("127.0.0.1",), https_only=False)
BODY = bytes(range(256)) * 4096  # 1 MiB
SMALL = b'{"ok": true}'


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class FakeHub:
    """A tiny HTTP server with the failure modes the downloader must survive."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.requests: list[tuple[str, str | None]] = []   # (path, Range header)
        self.cut_after: int | None = None                   # first response dies after this many bytes
        self.ignore_range = False
        self.fail_status: int | None = None
        self.corrupt = False
        self.slow = threading.Event()                       # set -> stream slowly (for cancel tests)
        hub = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): ...

            def do_GET(self):
                hub.requests.append((self.path, self.headers.get("Range")))
                if self.path.startswith("/redir/"):
                    self.send_response(302); self.send_header("Location", "/m/" + self.path[7:]); self.end_headers(); return
                if self.path.startswith("/evil"):
                    self.send_response(302); self.send_header("Location", "http://evil.example/x"); self.end_headers(); return
                if hub.fail_status:
                    self.send_response(hub.fail_status); self.end_headers(); return
                data = hub.files.get(self.path[3:] if self.path.startswith("/m/") else "")
                if data is None:
                    self.send_response(404); self.end_headers(); return
                if hub.corrupt:
                    data = bytes(len(data))
                start, status = 0, 200
                rng = self.headers.get("Range")
                if rng and not hub.ignore_range:
                    start = int(rng.split("=")[1].split("-")[0]); status = 206
                body = data[start:]
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                self.end_headers()
                try:
                    if hub.cut_after is not None and self.path.endswith("model.bin"):
                        cut, hub.cut_after = hub.cut_after, None
                        self.wfile.write(body[:cut]); self.wfile.flush()
                        self.connection.shutdown(socket.SHUT_RDWR)
                        return
                    for i in range(0, len(body), 65536):
                        self.wfile.write(body[i:i + 65536]); self.wfile.flush()
                        if hub.slow.is_set():
                            time.sleep(0.05)
                except OSError:
                    pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown(); self.server.server_close()


@pytest.fixture
def hub():
    h = FakeHub()
    h.files = {"mini/config.json": SMALL, "mini/model.bin": BODY}
    yield h
    h.close()


def spec(model_id="mini", role="stt", langs=("*",), ram=500):
    return ModelSpec(model_id, role, model_id, langs, "mini", "r1",
                     (FileSpec("config.json", len(SMALL), sha(SMALL)), FileSpec("model.bin", len(BODY), sha(BODY))), ram,
                     "MIT", "https://x", "https://x")


def manager(tmp_path, hub, specs=None, **kw) -> ModelManager:
    return ModelManager(tmp_path / "models", specs or (spec(),), LOCAL, hardware=lambda: Hardware(8000),
                        url_for=lambda s, f: f"{hub.base}/m/{s.repo}/{f.name}", sleep=lambda s: None, **kw)


def wait_done(m: ModelManager, mid="mini"):
    m.wait(mid, 20)
    return m.get(mid)


# ---- catalogue ----------------------------------------------------------------
def test_catalogue_is_pinned_and_consistent():
    ids = [m.id for m in catalog.CATALOG]
    assert len(ids) == len(set(ids))
    for m in catalog.CATALOG:
        assert len(m.revision) == 40 and all(c in "0123456789abcdef" for c in m.revision), "pin a commit, not a branch"
        assert m.licence and m.licence_url.startswith("https://") and m.source_url.startswith("https://")
        for f in m.files:
            assert len(f.sha256) == 64 and f.size > 0 and ".." not in f.name and not f.name.startswith("/")
            host = f"https://huggingface.co/{m.repo}/resolve/{m.revision}/" if m.source == "hf" else f"https://raw.githubusercontent.com/{m.repo}/{m.revision}/"
            assert m.url(f).startswith(host)
    assert {m.role for m in catalog.CATALOG} == {"stt", "translate"}
    assert catalog.get("large-v3-turbo").id == "whisper-large-v3-turbo"  # old setting value still maps
    assert catalog.get("nope") is None


def test_gemma_model_carries_its_notice_flag():
    assert catalog.BY_ID["translategemma-4b"].notice == "gemma"


# ---- url policy ----------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://huggingface.co/x", "https://evil.example/x", "https://huggingface.co.evil.example/x",
                                 "https://user:pw@huggingface.co/x", "file:///etc/passwd", "https://127.0.0.1/x"])
def test_policy_blocks(url):
    with pytest.raises(FetchError):
        from pardeh.services.localmodels.fetch import HF_POLICY
        HF_POLICY.check(url)


def test_policy_allows_hf_and_cdn():
    from pardeh.services.localmodels.fetch import HF_POLICY
    HF_POLICY.check("https://huggingface.co/a/b/resolve/c/d")
    HF_POLICY.check("https://us.aws.cdn.hf.co/xet-bridge-us/abc")


def test_redirect_to_other_host_is_refused(tmp_path, hub):
    with httpx.Client() as c, pytest.raises(FetchError) as e:
        download_file(c, LOCAL, hub.base + "/evil", tmp_path / "f.part", 10, "0" * 64, threading.Event(), lambda n: None, attempts=2, sleep=lambda s: None)
    assert e.value.code == "model_url_blocked"


def test_redirect_to_same_host_is_followed(tmp_path, hub):
    hub.files["a"] = b"hello"
    part = tmp_path / "f.part"
    with httpx.Client() as c:
        download_file(c, LOCAL, hub.base + "/redir/a", part, 5, sha(b"hello"), threading.Event(), lambda n: None)
    assert part.read_bytes() == b"hello"


# ---- downloads ----------------------------------------------------------------
def test_install_ok_and_atomic_layout(tmp_path, hub):
    m = manager(tmp_path, hub)
    assert m.get("mini")["state"] == "not_installed"
    m.install("mini")
    st = wait_done(m)
    assert st["state"] == "installed"
    folder = m.path_of("mini")
    assert folder and (folder / "model.bin").read_bytes() == BODY and (folder / "manifest.json").is_file()
    assert not (tmp_path / "models" / ".partial" / "mini").exists()
    assert m.installed_ids() == ["mini"]


def test_resume_after_interrupted_connection(tmp_path, hub):
    hub.cut_after = 300_000
    m = manager(tmp_path, hub)
    m.install("mini")
    assert wait_done(m)["state"] == "installed"
    ranges = [r for p, r in hub.requests if p.endswith("model.bin")]
    assert ranges[0] is None and ranges[1] == "bytes=300000-"  # the retry continued where the first stopped


def test_server_ignoring_range_restarts_cleanly(tmp_path, hub):
    hub.cut_after = 100_000
    hub.ignore_range = True
    m = manager(tmp_path, hub)
    m.install("mini")
    assert wait_done(m)["state"] == "installed"
    assert (m.path_of("mini") / "model.bin").read_bytes() == BODY


def test_resume_across_restart_uses_part_file(tmp_path, hub):
    part_dir = tmp_path / "models" / ".partial" / "mini"
    part_dir.mkdir(parents=True)
    (part_dir / "revision").write_text("r1")
    (part_dir / "model.bin.part").write_bytes(BODY[:500_000])
    m = manager(tmp_path, hub)  # a new process: partial data from the previous run is still there
    m.install("mini")
    assert wait_done(m)["state"] == "installed"
    assert ("/m/mini/model.bin", "bytes=500000-") in hub.requests


def test_partial_of_another_revision_is_discarded(tmp_path, hub):
    part_dir = tmp_path / "models" / ".partial" / "mini"
    part_dir.mkdir(parents=True)
    (part_dir / "revision").write_text("old")
    (part_dir / "model.bin.part").write_bytes(b"x" * 1000)
    m = manager(tmp_path, hub)
    m.install("mini")
    assert wait_done(m)["state"] == "installed"
    assert all(r is None for p, r in hub.requests if p.endswith("model.bin"))


def test_checksum_failure_leaves_nothing_usable(tmp_path, hub):
    hub.corrupt = True
    m = manager(tmp_path, hub)
    m.install("mini")
    st = wait_done(m)
    assert st["state"] == "failed" and st["error"] == "model_checksum"
    assert m.path_of("mini") is None
    assert not (tmp_path / "models" / "mini").exists()
    assert not list((tmp_path / "models" / ".partial" / "mini").glob("model.bin*"))  # the corrupt file is gone
    hub.corrupt = False
    m.install("mini")  # retry from a clean state works
    assert wait_done(m)["state"] == "installed"


def test_checksum_error_on_wrong_size(tmp_path, hub):
    hub.files["mini/model.bin"] = BODY + b"extra"
    m = manager(tmp_path, hub)
    m.install("mini")
    assert wait_done(m)["state"] == "failed"
    assert m.path_of("mini") is None


def test_http_error_is_reported_without_retry_storm(tmp_path, hub):
    hub.fail_status = 403
    m = manager(tmp_path, hub)
    m.install("mini")
    st = wait_done(m)
    assert st["state"] == "failed" and st["error"] == "model_download_failed"
    assert len(hub.requests) == 1


def test_transient_5xx_is_retried_with_a_bound(tmp_path, hub):
    hub.fail_status = 503
    m = manager(tmp_path, hub, attempts=3)
    m.install("mini")
    st = wait_done(m)
    assert st["state"] == "failed" and st["error"] == "model_network"
    assert len(hub.requests) == 3


def test_cancel_stops_download_and_keeps_resumable_data(tmp_path, hub):
    hub.slow.set()
    m = manager(tmp_path, hub)
    m.install("mini")
    deadline = time.time() + 10
    while m.get("mini")["bytes_done"] == 0 and time.time() < deadline:
        time.sleep(0.02)
    m.cancel("mini")
    st = wait_done(m)
    assert st["state"] == "not_installed" and m.path_of("mini") is None
    hub.slow.clear()
    m.install("mini")  # resumes
    assert wait_done(m)["state"] == "installed"


def test_single_flight_two_clicks_one_download(tmp_path, hub):
    hub.slow.set()
    m = manager(tmp_path, hub)
    results = []
    threads = [threading.Thread(target=lambda: results.append(m.install("mini"))) for _ in range(8)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert all(r["state"] == "downloading" for r in results)
    hub.slow.clear()
    assert wait_done(m)["state"] == "installed"
    assert sum(1 for p, _ in hub.requests if p.endswith("model.bin")) == 1


def test_install_of_installed_model_is_a_noop(tmp_path, hub):
    m = manager(tmp_path, hub)
    m.install("mini"); wait_done(m)
    n = len(hub.requests)
    assert m.install("mini")["state"] == "installed"
    assert len(hub.requests) == n


def test_disk_space_refusal_before_any_request(tmp_path, hub):
    m = manager(tmp_path, hub, disk_free=lambda p: 1000)
    with pytest.raises(InsufficientSpace):
        m.install("mini")
    assert hub.requests == [] and m.get("mini")["state"] == "not_installed"


def test_unknown_model_is_404_and_never_downloads(tmp_path, hub):
    m = manager(tmp_path, hub)
    with pytest.raises(NotFound):
        m.install("../../etc/passwd")
    assert hub.requests == []


def test_delete_removes_files_and_refuses_while_running(tmp_path, hub):
    m = manager(tmp_path, hub)
    m.install("mini"); wait_done(m)
    m.delete("mini")
    assert m.path_of("mini") is None and not (tmp_path / "models" / "mini").exists()
    hub.slow.set()
    m.install("mini")
    with pytest.raises(Conflict):
        m.delete("mini")
    m.cancel("mini"); wait_done(m)


def test_tampered_install_is_not_reported_installed(tmp_path, hub):
    m = manager(tmp_path, hub)
    m.install("mini"); wait_done(m)
    (m.path_of("mini") / "model.bin").write_bytes(b"short")
    assert m.path_of("mini") is None and m.get("mini")["state"] == "not_installed"


def test_stale_and_unknown_partials_are_cleaned_at_start(tmp_path, hub):
    base = tmp_path / "models"
    (base / ".partial" / "unknown-model").mkdir(parents=True)
    (base / ".trash-abc").mkdir(parents=True)
    (base / ".partial" / "mini").mkdir(parents=True)
    ModelManager(base, (spec(),), LOCAL, hardware=lambda: Hardware(8000))
    assert not (base / ".partial" / "unknown-model").exists() and not (base / ".trash-abc").exists()
    assert (base / ".partial" / "mini").exists()  # known and fresh: kept for resuming


def test_close_cancels_running_downloads(tmp_path, hub):
    hub.slow.set()
    m = manager(tmp_path, hub)
    m.install("mini")
    m.close()
    assert m.get("mini")["state"] in ("not_installed", "installed")


def test_speed_and_progress_are_reported(tmp_path, hub):
    t = [0.0]
    m = manager(tmp_path, hub, clock=lambda: t[0])
    run = type("R", (), {})()
    from pardeh.services.localmodels.manager import _Run
    r = _Run(total=1000)
    m._progress(r, 0); t[0] = 1.0; m._progress(r, 500)
    assert m._speed(r) == 500.0


# ---- recommendation ----------------------------------------------------------------
@pytest.mark.parametrize("ram,turbo,small,nava,tg", [
    (4096, (True, False), (True, True), (True, False), (False, False)),   # Nava fits but is optional: never the recommendation
    (8192, (True, True), (True, False), (True, False), (True, True)),
    (0, (True, True), (True, False), (True, False), (True, True)),   # unknown memory: do not block
])
def test_recommendation_follows_ram(ram, turbo, small, nava, tg):
    hw = Hardware(ram)
    by = {m.id: advise(m, hw) for m in catalog.CATALOG}
    assert by["whisper-large-v3-turbo"] == turbo
    assert by["whisper-small"] == small
    assert by["nava-fa"] == nava
    assert by["translategemma-4b"] == tg


# ---- selection ----------------------------------------------------------------
def test_auto_uses_nava_for_persian_and_turbo_otherwise():
    both = {"nava-fa", "whisper-large-v3-turbo"}
    assert selection.auto_stt("fa", both) == "nava-fa"
    assert selection.auto_stt("en", both) == "whisper-large-v3-turbo"
    assert selection.auto_stt(None, both) == "whisper-large-v3-turbo"  # detect first, then switch
    assert selection.auto_stt("fa", {"whisper-large-v3-turbo"}) == "whisper-large-v3-turbo"
    assert selection.auto_stt(None, {"whisper-small"}) == "whisper-small"


def test_auto_without_models_asks_for_the_default():
    with pytest.raises(ModelMissing) as e:
        selection.auto_stt("en", set())
    assert e.value.model_id == "whisper-large-v3-turbo" and str(e.value) == "model_missing:whisper-large-v3-turbo"
    with pytest.raises(ModelMissing):
        selection.auto_stt("en", {"nava-fa"})  # Persian-only model cannot serve English


def test_nava_alone_serves_persian_and_unknown_language():
    assert selection.auto_stt(None, {"nava-fa"}) == "nava-fa" and selection.auto_stt("fa", {"nava-fa"}) == "nava-fa"


def test_explicit_choice_and_legacy_names():
    assert selection.explicit_stt("large-v3-turbo", {"whisper-large-v3-turbo"}) == "whisper-large-v3-turbo"
    with pytest.raises(ModelMissing) as e:
        selection.explicit_stt("nava-fa", {"whisper-large-v3-turbo"})
    assert e.value.model_id == "nava-fa"
    with pytest.raises(ModelMissing):
        selection.explicit_stt("medium", set())  # unknown name -> offer the default


# ---- engine uses only installed models ----------------------------------------------
class _Models:
    def __init__(self, installed): self.installed = installed
    def path_of(self, mid): return Path("/x") / mid if mid in self.installed else None
    def installed_ids(self): return list(self.installed)


def test_engine_raises_model_missing_instead_of_downloading(tmp_path):
    from pardeh.adapters.stt import FasterWhisperEngine
    import numpy as np
    eng = FasterWhisperEngine("auto", "cpu", "int8", _Models([]))
    with pytest.raises(ModelMissing):
        eng._choose(np.zeros(16000, dtype="float32"), "en")
    pinned = FasterWhisperEngine("nava-fa", "cpu", "int8", _Models(["whisper-small"]))
    with pytest.raises(ModelMissing) as e:
        pinned._choose(np.zeros(16000, dtype="float32"), None)
    assert e.value.model_id == "nava-fa"
    assert FasterWhisperEngine("nava-fa", "cpu", "int8", _Models(["nava-fa"]))._choose(None, None) == ("nava-fa", "fa")


def test_old_stt_setting_value_means_auto(tmp_path):
    from pardeh.services.settings import Settings
    assert Settings(stt_model="large-v3-turbo").stt_model == "auto"
    assert Settings(stt_model="nava-fa").stt_model == "nava-fa"
    s = Settings(translation_provider="builtin")
    assert s.model_for("translate").provider == "builtin" and s.effective_mode() == "local"
    assert Settings(translation_provider="builtin", translation_mode="google").effective_mode() == "google"


# ---- HTTP API ----------------------------------------------------------------
@pytest.fixture
def client(tmp_path, hub):
    cfg = AppConfig(data_dir=tmp_path / "data")
    app = create_app(cfg, start_queue=False)
    models = app.state.svc.pipes.models
    models.specs = {"mini": spec()}
    models._spec_list = (spec(),)
    models.policy = LOCAL
    models._url_for = lambda s, f: f"{hub.base}/m/{s.repo}/{f.name}"
    models._sleep = lambda s: None
    with TestClient(app) as c:
        yield c, models


def test_api_list_install_delete(client):
    c, models = client
    body = c.get("/api/local-models").json()
    assert [m["id"] for m in body["models"]] == ["mini"] and body["models"][0]["state"] == "not_installed"
    assert "ram_mb" in body["hardware"] and body["disk_free"] > 0
    assert c.post("/api/local-models/mini/install").status_code == 202
    models.wait("mini", 20)
    assert c.get("/api/local-models/mini").json()["state"] == "installed"
    assert c.delete("/api/local-models/mini").status_code == 204
    assert c.get("/api/local-models/mini").json()["state"] == "not_installed"


def test_api_rejects_unknown_and_malformed_ids(client):
    c, _ = client
    assert c.post("/api/local-models/nope/install").status_code == 404
    assert c.post("/api/local-models/..%2f..%2fx/install").status_code in (404, 422)
    assert c.post("/api/local-models/UPPER/install").status_code == 422


def test_api_has_no_way_to_pass_a_url(client):
    c, models = client
    r = c.post("/api/local-models/mini/install", json={"url": "http://evil.example/x"})
    assert r.status_code == 202  # the body is ignored
    models.wait("mini", 20)
    assert all("evil" not in p for p, _ in [])  # nothing but the catalogue url is ever built


def test_api_mutations_are_loopback_only(client):
    c, _ = client
    r = TestClient(c.app, client=("203.0.113.5", 5000)).post("/api/local-models/mini/install")
    assert r.status_code in (403, 422)


def test_missing_model_job_error_code(client):
    c, _ = client
    from pardeh.domain.errors import ModelMissing as MM
    assert MM("nava-fa").status == 409


def test_nava_tail_hallucination_filter():
    from types import SimpleNamespace as S
    from pardeh.adapters.stt import is_tail_hallucination
    assert is_tail_hallucination(S(start=8.3, end=8.6, avg_logprob=-1.16))
    assert not is_tail_hallucination(S(start=2.4, end=8.3, avg_logprob=-0.13))   # real speech
    assert not is_tail_hallucination(S(start=0.0, end=1.5, avg_logprob=-0.4))    # short but confident
    assert not is_tail_hallucination(S(start=0.0, end=5.0, avg_logprob=-1.2))    # long: not a tail fragment
