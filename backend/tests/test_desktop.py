"""Desktop shell support: per-launch token gate, bundled tool lookup, version and OS data dir."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from pardeh import runtime
from pardeh.api.app import create_app
from pardeh.config import AppConfig
from pardeh.version import read_version

TOKEN = "t" * 32


def _client(tmp_path: Path, **kw) -> TestClient:
    return TestClient(create_app(AppConfig(data_dir=tmp_path / "data", **kw), start_queue=False))


def test_launch_token_gate(tmp_path):
    c = _client(tmp_path, launch_token=TOKEN)
    assert c.get("/api/health").json()["status"] == "ok"  # the shell polls this before it has a cookie
    assert c.get("/api/videos").status_code == 401  # loopback alone is not enough
    assert c.get("/api/videos", headers={"x-pardeh-token": "wrong"}).status_code == 401
    assert c.get("/api/videos", headers={"x-pardeh-token": TOKEN}).status_code == 200
    assert c.get("/__launch?t=wrong", follow_redirects=False).status_code == 401
    r = c.get(f"/__launch?t={TOKEN}", follow_redirects=False)
    assert r.status_code == 303 and "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/api/videos").status_code == 200  # the cookie set by /__launch is kept by the client
    assert c.post("/api/desktop/shutdown").status_code == 202


def test_no_token_means_unchanged_behaviour(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/videos").status_code == 200
    assert c.post("/api/desktop/shutdown").status_code in (404, 405)  # route only exists in desktop mode


def test_bundled_tools_come_first_on_path(tmp_path, monkeypatch):
    (tmp_path / "ffmpeg").mkdir()
    monkeypatch.setenv("PARDEH_FFMPEG_DIR", str(tmp_path / "ffmpeg"))
    monkeypatch.setenv("PATH", "/usr/bin")
    runtime.prepend_tool_dirs()
    assert os.environ["PATH"].split(os.pathsep)[0] == str(tmp_path / "ffmpeg")


def test_version_and_data_dir():
    assert read_version().count(".") == 2
    assert runtime.default_data_dir().name == "Oly"


def test_legacy_data_is_copied_once_and_never_deleted(tmp_path):
    old, new = tmp_path / "Pardeh", tmp_path / "Pisheyar"
    (old / "media").mkdir(parents=True)
    (old / "pardeh.db").write_text("library")
    (old / "media" / "a.txt").write_text("video")
    assert runtime.migrate_legacy_data(new, old) is True
    assert (new / "pardeh.db").read_text() == "library" and (new / "media" / "a.txt").exists()
    assert (old / "pardeh.db").exists()  # the old folder stays
    (new / "pardeh.db").write_text("changed in Pisheyar")
    assert runtime.migrate_legacy_data(new, old) is False  # second start: nothing is overwritten
    assert (new / "pardeh.db").read_text() == "changed in Pisheyar"
    assert not (tmp_path / "Pisheyar.migrating").exists()


def test_migration_recovers_from_an_interrupted_copy_and_ignores_missing_legacy(tmp_path):
    old, new = tmp_path / "Pardeh", tmp_path / "Pisheyar"
    assert runtime.migrate_legacy_data(new, old) is False  # nothing to migrate
    old.mkdir()
    (old / "f").write_text("x")
    (tmp_path / "Pisheyar.migrating").mkdir()  # leftover of a crash: not a valid target
    (tmp_path / "Pisheyar.migrating" / "partial").write_text("p")
    assert runtime.migrate_legacy_data(new, old) is True
    assert (new / "f").exists() and not (new / "partial").exists()


def test_oly_env_alias_wins_over_pardeh(monkeypatch):
    monkeypatch.setenv("PARDEH_PORT", "1111")
    assert runtime.env("PORT") == "1111"
    monkeypatch.setenv("OLY_PORT", "2222")
    assert runtime.env("PORT") == "2222"


def test_open_link_opens_only_fixed_links_in_desktop_mode(tmp_path, monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr("pardeh.api.app.webbrowser.open", lambda url, new=0: opened.append(url))
    c = _client(tmp_path, launch_token=TOKEN)
    h = {"x-pardeh-token": TOKEN}
    info = c.get("/api/system", headers=h).json()
    assert info["desktop"] is True and info["links"]["repo"].startswith("https://github.com/")
    assert c.post("/api/system/open-link/repo", headers=h).status_code == 204
    assert c.post("/api/system/open-link/evil", headers=h).status_code == 404  # never a URL from the client
    assert c.post("/api/system/open-link/repo").status_code == 401  # the launch token is still required
    assert opened == [info["links"]["repo"]]
    plain = _client(tmp_path / "b")
    assert plain.get("/api/system").json()["desktop"] is False
    assert plain.post("/api/system/open-link/repo").status_code == 422  # from source the browser opens links itself
    assert opened == [info["links"]["repo"]]


def test_open_url_only_opens_https_links_on_the_allowlist_or_from_the_library(tmp_path, monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr("pardeh.api.app.webbrowser.open", lambda url, new=0: opened.append(url))
    c = _client(tmp_path, launch_token=TOKEN)
    h = {"x-pardeh-token": TOKEN}
    post = lambda url: c.post("/api/system/open-url", json={"url": url}, headers=h)  # noqa: E731
    assert post("https://huggingface.co/google/gemma").status_code == 204
    for bad in ("http://huggingface.co/x", "https://evil.example/x", "file:///C:/Windows/notepad.exe", "javascript:alert(1)",
                "https://user:pw@github.com/x", "https://github.com/x y", "https://github.com.evil.example/"):
        assert post(bad).status_code == 422, bad
    c.app.state.svc.lib.upsert_youtube_video("abcdefghijk", "T", 1.0, "https://vimeo.example/watch/1")
    assert post("https://vimeo.example/watch/1").status_code == 204  # a library video's own source
    assert c.post("/api/system/open-url", json={"url": "https://github.com/x"}).status_code == 401
    assert opened == ["https://huggingface.co/google/gemma", "https://vimeo.example/watch/1"]
    plain = _client(tmp_path / "b")
    assert plain.post("/api/system/open-url", json={"url": "https://github.com/x"}).status_code == 422


def test_health_identifies_the_engine_and_proves_the_token_without_revealing_it(tmp_path):
    import hashlib
    c = _client(tmp_path, launch_token=TOKEN)
    h = c.get("/api/health", params={"challenge": "ab12"}).json()
    assert h["pid"] == os.getpid() and h["proof"] == hashlib.sha256(f"{TOKEN}:ab12".encode()).hexdigest() and TOKEN not in str(h)
    assert "proof" not in c.get("/api/health").json()
    assert c.get("/api/health", params={"challenge": "zz"}).status_code == 422


def test_second_engine_on_the_same_data_folder_is_refused(tmp_path):
    import subprocess
    import sys
    from pardeh import instance
    instance.acquire(tmp_path / "locked", 4321)
    code = ("import sys; sys.path.insert(0, %r)\nfrom pathlib import Path\nfrom pardeh import instance\n"
            "try:\n    instance.acquire(Path(%r), 1)\nexcept instance.AlreadyRunning as e:\n    print('refused', e.owner)\n"
            % (str(Path(__file__).resolve().parents[1]), str(tmp_path / "locked")))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60).stdout
    assert out.startswith("refused") and "port=4321" in out


def test_test_client_names_are_accepted_only_under_pytest(monkeypatch):
    from pardeh.services.lan import is_loopback
    from pardeh.testmode import is_test_host
    assert is_test_host("testserver") and is_loopback("testclient")
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    assert not is_test_host("testserver") and not is_loopback("testclient")


def test_health_exposes_the_actual_and_the_preferred_loopback_port(tmp_path, monkeypatch):
    from pardeh import config
    monkeypatch.setenv("OLY_PORT", "40123")
    monkeypatch.setenv("OLY_PORT_PREFERRED", "40000")  # the shell's stable port was taken: it fell back to 40123
    cfg = config.load_config()
    assert (cfg.port, cfg.preferred_port) == (40123, 40000)
    monkeypatch.delenv("OLY_PORT_PREFERRED")
    assert config.load_config().preferred_port == 0
    c = _client(tmp_path)
    h = c.get("/api/health").json()
    assert h["preferred_port"] == h["port"]  # without a shell the two are the same
