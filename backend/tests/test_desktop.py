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
    old, new = tmp_path / "Pardeh", tmp_path / "Oly"
    (old / "media").mkdir(parents=True)
    (old / "pardeh.db").write_text("library")
    (old / "media" / "a.txt").write_text("video")
    assert runtime.migrate_legacy_data(new, old) is True
    assert (new / "pardeh.db").read_text() == "library" and (new / "media" / "a.txt").exists()
    assert (old / "pardeh.db").exists()  # the old folder stays
    (new / "pardeh.db").write_text("changed in Oly")
    assert runtime.migrate_legacy_data(new, old) is False  # second start: nothing is overwritten
    assert (new / "pardeh.db").read_text() == "changed in Oly"
    assert not (tmp_path / "Oly.migrating").exists()


def test_migration_recovers_from_an_interrupted_copy_and_ignores_missing_legacy(tmp_path):
    old, new = tmp_path / "Pardeh", tmp_path / "Oly"
    assert runtime.migrate_legacy_data(new, old) is False  # nothing to migrate
    old.mkdir()
    (old / "f").write_text("x")
    (tmp_path / "Oly.migrating").mkdir()  # leftover of a crash: not a valid target
    (tmp_path / "Oly.migrating" / "partial").write_text("p")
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
