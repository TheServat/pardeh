"""Release hardening: import URL and id validation, ffmpeg protocol whitelist, origin/host/CSRF guard, log redaction,
private secret files, LAN limits, idempotent enqueue, security headers, licence endpoint and the licence checker."""
from __future__ import annotations

import importlib.util
import logging
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pardeh import logredact
from pardeh.adapters import privatefile
from pardeh.adapters.ffrun import MediaError, PROTOCOL_WHITELIST, local_inputs_only, run_ffmpeg
from pardeh.adapters.ytdlp import ALLOWED_EXTRACTORS, Probe, YtDlpDownloader
from pardeh.api.app import create_app
from pardeh.api.guard import OriginPolicy, SECURITY_HEADERS
from pardeh.config import AppConfig
from pardeh.domain.errors import Invalid
from pardeh.domain.urls import validate_import_url, validate_yt_id
from pardeh.services import lan as lan_mod

from .conftest import FakeDownloader, FakeStt, FakeTranslator

ROOT = Path(__file__).resolve().parents[2]
NOT_A_FORM = {"X-Oly-Client": ""}  # what a foreign page sends: no custom header


# ---- M1: import URLs and ids -------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtube.com/watch?v=dQw4w9WgXcQ", "https://m.youtube.com/watch?v=x",
    "https://music.youtube.com/watch?v=x", "https://youtu.be/dQw4w9WgXcQ", "https://www.youtube-nocookie.com/embed/x",
    "http://www.youtube.com/playlist?list=PLabcdefghij",
])
def test_import_url_accepts_youtube_hosts(url):
    assert validate_import_url(url) == url


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8765/api/settings", "http://localhost/x", "http://[::1]/x", "http://192.168.1.1/admin", "http://169.254.169.254/latest",
    "https://evil.example/video.mp4", "https://youtube.com.evil.example/watch?v=x", "https://evilyoutube.com/", "https://www.youtube.com.evil.example/",
    "https://youtube.com@evil.example/", "https://evil.example\\@youtube.com/", "https://user:pw@www.youtube.com/watch?v=x",
    "https://www.youtube.com:8443/watch?v=x", "file:///etc/passwd", "ftp://youtube.com/x", "javascript:alert(1)", "https://www.youtube.com/ watch",
    "https://www.youtube.com/\nHost: evil", "//www.youtube.com/watch?v=x", "https://xn--youtube-9ua.com/", "",
])
def test_import_url_refuses_everything_else(url):
    with pytest.raises(Invalid):
        validate_import_url(url)


@pytest.mark.parametrize("bad", ["../../../pwn", "..", ".", "a/b", "a\\b", "C:\\x", "", "x" * 65, "a b", "a\x00b", "é", "id.mp4", None, 5])
def test_yt_id_must_be_a_single_safe_component(bad):
    with pytest.raises(Invalid):
        validate_yt_id(bad)


def test_yt_id_accepts_normal_ids():
    for ok in ("dQw4w9WgXcQ", "a_b-C", "x" * 64, "PL12345678901234567890123456789012"):
        assert validate_yt_id(ok) == ok


def test_downloads_api_refuses_non_youtube_url(env):
    for url in ("http://127.0.0.1:8765/api/health", "https://evil.example/x.mp4", "file:///C:/Windows/win.ini"):
        r = env.post("/api/downloads", json={"url": url})
        assert r.status_code == 422, url  # Invalid
    assert env.get("/api/jobs").json() == []


def test_traversal_id_from_extractor_never_reaches_a_path(env):
    pipes, calls = env.svc.pipes, []
    env.dl.download = lambda *a, **k: calls.append(a)  # must never be reached
    with pytest.raises(Invalid):
        pipes.queue_video("../../../pwn", "t", 1.0, "https://www.youtube.com/watch?v=x")
    # a probe that returns an odd id for a single video is refused before anything is queued
    env.dl.probe = lambda url, h: Probe("video", "../../pwn", "t", url, 1.0)
    job = env.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=abcdefghijk"}).json()
    from tests.conftest import wait_jobs
    jobs = wait_jobs(env)
    assert [j for j in jobs if j["id"] == job["id"]][0]["status"] == "failed" and not calls
    assert not (env.svc.settings.storage_root() / "videos").exists() or not any(p.name == "pwn" for p in env.svc.settings.storage_root().rglob("*"))


def test_playlist_entries_with_odd_ids_are_skipped(env):
    from pardeh.adapters.ytdlp import Entry
    env.dl.probe = lambda url, h: Probe("playlist", "PL1", "L", url, entries=[
        Entry("../../x", "bad", "https://www.youtube.com/watch?v=1"), Entry("goodid00001", "ok", "https://www.youtube.com/watch?v=goodid00001")])
    env.post("/api/downloads", json={"url": "https://www.youtube.com/playlist?list=PLabcdefghij"})
    from tests.conftest import wait_jobs
    wait_jobs(env)
    ids = [v["youtube_id"] for v in env.get("/api/videos").json()]
    assert ids == ["goodid00001"]


def test_stored_download_payload_is_revalidated(env):
    from pardeh.services.jobs import JobContext
    import threading
    ctx = JobContext(1, {"yt_id": "../../pwn", "url": "https://www.youtube.com/watch?v=x", "video_id": 1}, threading.Event(), env.svc.queue)
    with pytest.raises(Invalid):
        env.svc.pipes.download(ctx)
    ctx.payload["yt_id"], ctx.payload["url"] = "abcdefghijk", "http://127.0.0.1:9/x"
    with pytest.raises(Invalid):
        env.svc.pipes.download(ctx)


def test_ytdlp_only_allows_youtube_extractors_and_has_no_generic():
    opts = _bare_downloader()._base()
    assert opts["allowed_extractors"] == ALLOWED_EXTRACTORS and opts["enable_file_urls"] is False
    yt = pytest.importorskip("yt_dlp")
    with yt.YoutubeDL({**opts, "quiet": True}) as ydl:
        with pytest.raises(yt.utils.DownloadError, match="No suitable extractor"):  # offline: refused before any request
            ydl.extract_info("http://127.0.0.1:9/video.mp4", download=False)


def _bare_downloader() -> YtDlpDownloader:
    return YtDlpDownloader(use_override=False)


def test_downloader_methods_refuse_foreign_urls_before_any_request():
    d = _bare_downloader()
    with pytest.raises(Invalid):
        d._probe("http://127.0.0.1:9/x", 360)
    with pytest.raises(Invalid):
        d._feed("http://169.254.169.254/", 5)
    with pytest.raises(Invalid):
        d.download("file:///etc/passwd", Path("."), 360, lambda *a: None, __import__("threading").Event())


# ---- M1: ffmpeg protocol whitelist -------------------------------------------------------------------------------
def test_every_input_gets_the_protocol_whitelist():
    out = local_inputs_only(["-y", "-i", "a.mp4", "-i", "b.srt", "-c", "copy", "o.mkv"])
    assert out == ["-y", *PROTOCOL_WHITELIST, "-i", "a.mp4", *PROTOCOL_WHITELIST, "-i", "b.srt", "-c", "copy", "o.mkv"]
    assert PROTOCOL_WHITELIST == ["-protocol_whitelist", "file,pipe"]


def test_ffmpeg_refuses_network_inputs(tmp_path):
    with pytest.raises(MediaError, match="(?i)whitelist|not on whitelist|Protocol"):
        run_ffmpeg(["-i", "http://127.0.0.1:9/a.mp4", "-f", "null", "-"], timeout=30)


def test_playlist_file_cannot_pull_a_url(tmp_path):
    """A crafted local playlist (concat/HLS) that points at http:// is refused instead of fetched."""
    pl = tmp_path / "a.m3u8"
    pl.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nhttp://127.0.0.1:9/seg.ts\n#EXT-X-ENDLIST\n")
    with pytest.raises(MediaError):
        run_ffmpeg(["-i", str(pl), "-f", "null", "-"], timeout=30)


def test_media_helpers_use_the_whitelist(monkeypatch, tmp_path):
    from pardeh.adapters import media
    seen: list[list[str]] = []
    monkeypatch.setattr(subprocess, "run", lambda argv, **k: (seen.append(argv), subprocess.CompletedProcess(argv, 0, stdout='{"format":{"duration":"1"}}'))[1])
    media.probe_duration(tmp_path / "v.mp4")
    media.make_thumbnail(tmp_path / "v.mp4", tmp_path / "t.jpg", 1.0)
    media.make_sprite(tmp_path / "v.mp4", tmp_path / "s.jpg", 2, 1)
    assert len(seen) == 3 and all("-protocol_whitelist" in a and a[a.index("-protocol_whitelist") + 1] == "file,pipe" for a in seen)
    assert all(a.index("-protocol_whitelist") < (a.index("-i") if "-i" in a else len(a)) for a in seen)


# ---- M5: Host, Origin, CSRF ---------------------------------------------------------------------------------------
@pytest.fixture
def app_env(tmp_path, sample_mp4):
    cfg = AppConfig(data_dir=tmp_path / "data", port=8765)
    app = create_app(cfg, FakeDownloader(sample_mp4), lambda: FakeStt(), lambda: FakeTranslator(), start_queue=False)
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


def test_exact_app_origins_are_accepted(app_env):
    for origin in ("http://127.0.0.1:8765", "http://localhost:8765", "tauri://localhost", "http://tauri.localhost", "https://tauri.localhost"):
        r = app_env.post("/api/playlists", json={"name": "p"}, headers={"Origin": origin})
        assert r.status_code == 201, origin


@pytest.mark.parametrize("origin", ["null", "https://evil.example", "http://localhost:5173", "http://127.0.0.1:9999", "http://127.0.0.1",
                                    "https://127.0.0.1:8765", "http://localhost.evil.example:8765", "http://evil.example:8765", "chrome-extension://abc"])
def test_every_other_origin_is_refused(app_env, origin):
    assert app_env.post("/api/playlists", json={"name": "p"}, headers={"Origin": origin}).status_code == 403
    assert app_env.get("/api/videos", headers={"Origin": origin}).status_code == 403  # also for reads
    assert app_env.get("/api/health", headers={"Origin": origin}).status_code == 200  # the liveness probe stays open


def test_dns_rebinding_hosts_are_refused(app_env):
    for host in ("evil.example", "evil.example:8765", "127.0.0.1:9999", "localhost:9999", "localhost.evil.example:8765", "127.0.0.1"):
        assert app_env.get("/api/health", headers={"Host": host}).status_code == 400, host
    for host in ("127.0.0.1:8765", "localhost:8765", "[::1]:8765"):
        assert app_env.get("/api/health", headers={"Host": host}).status_code == 200, host


def test_state_changing_requests_need_the_client_header(app_env):
    for method, url, kw in (("post", "/api/playlists", {"json": {"name": "p"}}), ("put", "/api/settings", {"json": {"language": "en"}}),
                            ("delete", "/api/jobs", {}), ("post", "/api/downloads", {"json": {"url": "https://youtu.be/abcdefghijk"}})):
        r = getattr(app_env, method)(url, headers=NOT_A_FORM, **kw)
        assert r.status_code == 403 and r.json()["detail"] == "csrf_header_required", (method, url)
    assert app_env.get("/api/videos", headers=NOT_A_FORM).status_code == 200  # reads need no header
    assert app_env.post("/api/playlists", json={"name": "p"}).status_code == 201


def test_desktop_token_header_also_counts_as_csrf_proof(tmp_path):
    cfg = AppConfig(data_dir=tmp_path / "d", port=8765, launch_token="s3cret")
    with TestClient(create_app(cfg, start_queue=False), base_url="http://127.0.0.1:8765") as c:
        assert c.post("/api/desktop/shutdown", headers={**NOT_A_FORM, "x-pardeh-token": "s3cret"}).status_code == 202
        assert c.post("/api/playlists", json={"name": "x"}, headers=NOT_A_FORM).status_code == 401  # no token at all


def test_extension_cookie_endpoint_keeps_its_own_rules(app_env):
    r = app_env.post("/api/cookies", content=b"x", headers={**NOT_A_FORM, "Origin": "chrome-extension://abcdefghijklmnop"})
    assert r.status_code == 403  # wrong token, but it got past the guard to the handler's own check


def test_dev_origin_must_be_listed_explicitly(tmp_path, monkeypatch):
    monkeypatch.setenv("OLY_DEV_ORIGINS", "http://127.0.0.1:5173")
    with TestClient(create_app(AppConfig(data_dir=tmp_path / "d", port=8765), start_queue=False), base_url="http://127.0.0.1:8765") as c:
        assert c.post("/api/playlists", json={"name": "p"}, headers={"Origin": "http://127.0.0.1:5173"}).status_code == 201
        assert c.post("/api/playlists", json={"name": "p"}, headers={"Origin": "http://127.0.0.1:5174"}).status_code == 403


def test_origin_policy_unit():
    p = OriginPolicy(8765)
    assert p.origin_allowed("http://127.0.0.1:8765/", None, False) and not p.origin_allowed("http://127.0.0.1:8765/x", None, False)
    assert p.origin_allowed("http://192.168.1.20:8765", "192.168.1.20:8765", True)
    assert not p.origin_allowed("http://192.168.1.20:8765", "192.168.1.20:8765", False)  # LAN off
    assert not p.origin_allowed("http://192.168.1.21:8765", "192.168.1.20:8765", True)


# ---- LAN devices are read/play only ------------------------------------------------------------------------------
def test_lan_device_cannot_change_settings_import_update_or_models(tmp_path, sample_mp4, monkeypatch):
    monkeypatch.setattr(lan_mod, "local_addresses", lambda: ["192.168.1.10"])
    app = create_app(AppConfig(data_dir=tmp_path / "data"), FakeDownloader(sample_mp4), lambda: FakeStt(), lambda: FakeTranslator(), start_queue=False)
    with TestClient(app) as local:
        assert local.put("/api/settings", json={"lan_access": True}).status_code == 200
        token = local.get("/api/lan").json()["link"].split("#lan=")[1]
        phone = TestClient(app, base_url="http://192.168.1.20:8765", client=("192.168.1.20", 50000))
        assert phone.post("/api/lan/enter", json={"token": token}).status_code == 204
        assert phone.get("/api/videos").status_code == 200 and phone.post("/api/playlists", json={"name": "p"}).status_code == 201
        vid = tmp_path / "x.mp4"
        vid.write_bytes(b"x")
        blocked = [("put", "/api/settings", {"json": {"language": "en"}}), ("put", "/api/settings/secret", {"json": {"key": "gemini_api_key", "value": "k"}}),
                   ("post", "/api/videos/import", {"json": {"path": str(vid)}}), ("post", "/api/system/update-downloader", {}),
                   ("post", "/api/local-models/nava-fa/install", {}), ("post", "/api/cookies/upload", {"json": {"text": "x"}}),
                   ("get", "/api/cookies/pairing", {}), ("post", "/api/cookies/pairing/rotate", {}), ("delete", "/api/cookies", {}),
                   ("post", "/api/videos/upload", {"files": {"file": ("a.mp4", b"x")}})]
        for method, url, kw in blocked:
            r = getattr(phone, method)(url, **kw)
            assert r.status_code in (400, 403, 422), (url, r.status_code)  # 422: Invalid("models_local_only")
            assert "local_only" in r.text or "models_local_only" in r.text, url
        assert local.put("/api/settings", json={"language": "en"}).status_code == 200  # the PC itself still can


# ---- M6: log redaction ---------------------------------------------------------------------------------------------
def test_redact_strips_query_strings_and_tokens():
    assert logredact.redact('GET /__launch?t=abc123 HTTP/1.1') == 'GET /__launch?<redacted> HTTP/1.1'
    assert "abc" not in logredact.redact("failed for token=abc&x=1")
    assert logredact.redact("GET /api/videos HTTP/1.1") == "GET /api/videos HTTP/1.1"


def test_access_log_never_contains_the_launch_token():
    import io
    logredact.install()
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(logging.Formatter("%(message)s"))
    lg = logging.getLogger("uvicorn.access")
    old = lg.level
    lg.setLevel(logging.INFO)
    lg.addHandler(h)
    try:
        lg.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:5000", "GET", "/__launch?t=SECRETTOKEN", "1.1", 303)
        logging.getLogger("uvicorn.error").error("bad request /__launch?t=SECRETTOKEN")
    finally:
        lg.removeHandler(h)
        lg.setLevel(old)
    assert buf.getvalue().strip() == '127.0.0.1:5000 - "GET /__launch?<redacted> HTTP/1.1" 303'


def test_launch_flow_still_works_with_redaction(tmp_path):
    with TestClient(create_app(AppConfig(data_dir=tmp_path / "d", port=8765, launch_token="tok"), start_queue=False), base_url="http://127.0.0.1:8765") as c:
        r = c.get("/__launch?t=tok", follow_redirects=False)
        assert r.status_code == 303 and "pardeh_launch" in r.headers["set-cookie"]
        assert c.get("/api/videos").status_code == 200


# ---- secrets.json: 0600 atomically ----------------------------------------------------------------------------------
def test_private_file_is_created_with_mode_0600_and_replaced_atomically(tmp_path, monkeypatch):
    modes: list[int] = []
    real_open = os.open
    monkeypatch.setattr(os, "open", lambda p, flags, mode=0o777, **k: (modes.append(mode), real_open(p, flags, mode, **k))[1])
    target = tmp_path / "secrets.json"
    privatefile.write_private(target, '{"a": 1}')
    privatefile.write_private(target, '{"a": 2}')
    assert modes == [0o600, 0o600] and target.read_text() == '{"a": 2}'
    assert [p.name for p in tmp_path.iterdir()] == ["secrets.json"]  # no temp file left behind
    if sys.platform != "win32":
        assert target.stat().st_mode & 0o777 == 0o600


def test_failed_private_write_leaves_old_content_and_no_temp(tmp_path, monkeypatch):
    target = tmp_path / "s.json"
    privatefile.write_private(target, "old")
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        privatefile.write_private(target, "new")
    monkeypatch.undo()
    assert target.read_text() == "old" and [p.name for p in tmp_path.iterdir()] == ["s.json"]


def test_secrets_lan_token_and_cookies_use_private_writer(env):
    env.put("/api/settings/secret", json={"key": "gemini_api_key", "value": "k" * 12})
    assert "k" * 12 in env.svc.cfg.secrets_path.read_text()
    env.svc.discover.lan.token()
    assert (env.svc.cfg.data_dir / "lan_token").is_file()
    if sys.platform != "win32":
        for f in (env.svc.cfg.secrets_path, env.svc.cfg.data_dir / "lan_token"):
            assert f.stat().st_mode & 0o777 == 0o600


# ---- jobs: idempotent enqueue ---------------------------------------------------------------------------------------
def test_enqueue_returns_the_existing_job_not_none(env):
    q = env.svc.queue
    env.svc.queue.stop()
    a, created_a = q.enqueue("translate", "dup-key", {"video_id": 1})
    b, created_b = q.enqueue("translate", "dup-key", {"video_id": 1})
    assert created_a and not created_b and b is not None and b["id"] == a["id"]


def test_enqueue_survives_the_twin_finishing_between_insert_and_lookup(env, monkeypatch):
    from contextlib import contextmanager
    q = env.svc.queue
    q.stop()
    a, _ = q.enqueue("translate", "race-key", {"video_id": 1})
    real_tx, calls = q.db.tx, {"n": 0}

    @contextmanager
    def racy_tx():
        calls["n"] += 1
        if calls["n"] == 1:  # the insert conflicts, and the twin finishes before we look it up
            with real_tx() as c:
                c.execute("UPDATE jobs SET status='done' WHERE id=?", (a["id"],))
            raise sqlite3.IntegrityError("UNIQUE constraint failed: jobs.dedupe_key")
        with real_tx() as c:
            yield c

    monkeypatch.setattr(q.db, "tx", racy_tx)
    b, created = q.enqueue("translate", "race-key", {"video_id": 1})
    assert created and b["id"] != a["id"]  # the retry inserted a fresh job instead of crashing on a missing row


# ---- headers ------------------------------------------------------------------------------------------------------------
def test_security_headers_on_spa_api_and_early_refusals(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html>")
    with TestClient(create_app(AppConfig(data_dir=tmp_path / "d", frontend_dist=dist), start_queue=False)) as c:
        for r in (c.get("/"), c.get("/api/health"), c.get("/api/videos/999"), c.get("/api/health", headers={"Host": "evil.example"})):
            for k, v in SECURITY_HEADERS.items():
                assert r.headers.get(k) == v, (r.request.url, k)
    csp = SECURITY_HEADERS["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp and "script-src 'self'" in csp and "'unsafe-eval'" not in csp and "object-src 'none'" in csp
    assert SECURITY_HEADERS["X-Content-Type-Options"] == "nosniff" and SECURITY_HEADERS["Referrer-Policy"] == "no-referrer"


def test_built_frontend_has_no_inline_script_that_the_csp_would_block():
    index = ROOT / "frontend" / "dist" / "index.html"
    if not index.is_file():
        pytest.skip("frontend not built")
    import re
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", index.read_text("utf-8"))


# ---- licences ---------------------------------------------------------------------------------------------------------------
def test_licenses_endpoint(env):
    d = env.get("/api/licenses").json()
    assert d["license"] == "GPL-3.0-or-later" and d["source"] == "https://github.com/TheServat/pardeh"
    assert "Third-party notices" in d["notices"] and "Licence texts" not in d["notices"]


def _gen():
    spec = importlib.util.spec_from_file_location("gen_notices", ROOT / "scripts" / "gen_notices.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gen_notices"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("expr,ok", [
    ("MIT", True), ("Apache-2.0 OR MIT", True), ("BSD-3-Clause AND 0BSD AND MIT", True), ("GPL-3.0-or-later", True), ("MPL-2.0", True),
    ("Apache-2.0 WITH LLVM-exception", True), ("GPL-2.0-only", False), ("CC-BY-NC-4.0", False), ("SSPL-1.0", False), ("", False),
    ("MIT AND SSPL-1.0", False), ("SSPL-1.0 OR MIT", True), ("(MIT OR Apache-2.0) AND ISC", True), ("(GPL-2.0-only OR SSPL-1.0) AND MIT", False),
    ("LicenseRef-Proprietary", False), ("BUSL-1.1", False),
])
def test_licence_policy(expr, ok):
    assert _gen().expr_ok(expr) is ok


def test_all_python_and_npm_dependencies_are_gpl3_compatible():
    g = _gen()
    bad = [(i.eco, i.name, i.lic) for i in [*g.python_items(False), *g.npm_items()] if not i.ok]
    assert bad == []


def test_checker_exits_nonzero_for_a_disallowed_licence(tmp_path):
    g = _gen()
    item = g.Item("Python", "evil", "1", "SSPL-1.0")
    assert not item.ok and g.Item("Python", "fine", "1", "MIT").ok


def test_desktop_code_does_not_reference_the_proprietary_hub_sources():
    """The Hub is a separate proprietary service: the GPL desktop talks to it over HTTP only, never imports or bundles it."""
    import re
    # "/hub/..." is the desktop's own HTTP client (api/hub.py, services/hub/) and the Hub's public URL space, not a path into hub/
    pat = re.compile(r"(?i)(^|[\s'\"\\])hub[/\\]|\.\./hub|from\s+hub\b|import\s+hub\b")
    roots = [ROOT / "backend" / "pardeh", ROOT / "frontend" / "src", ROOT / "desktop" / "src-tauri" / "src"]
    hits = [str(f) for r in roots for f in r.rglob("*") if f.suffix in (".py", ".ts", ".vue", ".rs") and pat.search(f.read_text("utf-8", errors="ignore"))]
    assert hits == []
    assert "hub" not in (ROOT / "backend" / "pardeh.spec").read_text("utf-8").lower()
    assert (ROOT / "hub" / "LICENSE").read_text("utf-8").lstrip().startswith("Copyright") and "GNU General Public License" in (ROOT / "LICENSE").read_text("utf-8")
