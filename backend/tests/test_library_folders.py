"""Library folders: one download folder plus scan folders (validation, revisions, scanning, failure cases)."""
from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

import pytest

from pardeh.services.rescan import rescan


def folders(env):
    return env.get("/api/library/folders").json()


def save(env, paths, download, rev=None, **extra):
    rev = folders(env)["rev"] if rev is None else rev
    return env.put("/api/library/folders", json={"folders": [str(p) for p in paths], "download": str(download), "rev": rev, **extra})


def test_existing_single_storage_root_becomes_the_download_folder(tmp_path, env):
    # An old settings.json only has storage_root; no migration step: it is read as the download folder.
    mine = tmp_path / "mine"
    mine.mkdir()
    env.svc.settings.update({"storage_root": str(mine)})
    f = folders(env)
    assert [(x["path"], x["download"]) for x in f["folders"]] == [(str(mine.resolve()) if False else str(mine), True)]
    assert env.svc.settings.get().library_folders == []


def test_default_install_lists_the_default_media_folder_as_download(env):
    f = folders(env)["folders"]
    assert len(f) == 1 and f[0]["download"] and f[0]["path"].endswith("media") and f[0]["available"]  # created on first listing


def test_add_second_folder_and_change_download(tmp_path, env):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    r = save(env, [a, b], a)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [x["download"] for x in body["folders"]] == [True, False] and body["rev"] == 1
    assert body["folders"][0]["free"] > 0 and body["folders"][1]["available"]
    r = save(env, [a, b], b)
    assert [Path(x["path"]).name for x in r.json()["folders"]] == ["b", "a"]
    assert env.svc.settings.storage_root() == b.resolve()


@pytest.mark.parametrize("bad,code", [("relative/dir", "folder_relative"), ("", "folder_relative"), ("\\nodrive", "folder_relative")])
def test_relative_paths_are_refused(env, bad, code):
    r = save(env, [bad], bad)
    assert r.status_code == 422 and r.json()["detail"].startswith(code)


def test_missing_file_and_unlisted_download_are_refused(tmp_path, env):
    ok = tmp_path / "ok"
    ok.mkdir()
    f = tmp_path / "file.txt"
    f.write_text("x")
    assert save(env, [ok, tmp_path / "gone"], ok).json()["detail"].startswith("folder_missing:")
    assert save(env, [ok, f], ok).json()["detail"].startswith("folder_not_dir:")
    other = tmp_path / "other"
    other.mkdir()
    assert save(env, [ok], other).json()["detail"].startswith("download_not_listed")
    assert save(env, [], ok).json()["detail"] == "folder_empty"
    assert folders(env)["rev"] == 0  # nothing half-saved


def test_missing_download_folder_can_be_created_on_request(tmp_path, env):
    new = tmp_path / "new" / "dl"
    assert save(env, [new], new).status_code == 422
    r = save(env, [new], new, create=True)
    assert r.status_code == 200 and new.is_dir()


def test_duplicates_are_refused_case_insensitively_on_windows(tmp_path, env):
    a = tmp_path / "Media"
    a.mkdir()
    r = save(env, [a, str(a).upper() if __import__("os").name == "nt" else a], a)
    assert r.status_code == 422 and r.json()["detail"] == "folder_duplicate"


def test_nested_folders_are_refused(tmp_path, env):
    a = tmp_path / "a"
    (a / "inner").mkdir(parents=True)
    r = save(env, [a, a / "inner"], a)
    assert r.status_code == 422 and r.json()["detail"].startswith("folder_nested:")
    # a sibling with the same prefix is not nested
    (tmp_path / "a2").mkdir()
    assert save(env, [a, tmp_path / "a2"], a).status_code == 200


def test_download_folder_must_be_writable(tmp_path, env, monkeypatch):
    a = tmp_path / "ro"
    a.mkdir()
    monkeypatch.setattr("pardeh.services.folders._can_write", lambda p: False)
    assert save(env, [a], a).json()["detail"].startswith("folder_not_writable:")


def test_stale_revision_loses_and_concurrent_saves_do_not_interleave(tmp_path, env):
    dirs = []
    for n in "abcdefgh":
        (tmp_path / n).mkdir()
        dirs.append(tmp_path / n)
    start = folders(env)["rev"]
    results = []

    def go(i):
        results.append(save(env, [dirs[i]], dirs[i], rev=start).status_code)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == [200] + [409] * 7  # exactly one writer wins
    s = env.svc.settings.get()
    assert s.library_rev == start + 1 and len(s.library_folders) == 0  # a single consistent list
    assert Path(s.storage_root).name in "abcdefgh"


def test_generic_settings_put_cannot_overwrite_the_folder_list(tmp_path, env):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    save(env, [a, b], a)
    stale = {"storage_root": "C:/stale", "library_folders": [], "library_rev": 0, "ui_language": "en"}
    assert env.put("/api/settings", json=stale).status_code == 200
    s = env.svc.settings.get()
    assert s.ui_language == "en" and s.library_folders == [str(b.resolve())] and s.storage_root == str(a.resolve())


def test_folder_endpoints_are_local_only_and_csrf_guarded(env):
    assert env.get("/api/library/folders", headers={"X-Oly-Client": ""}).status_code in (200, 403)
    r = env.put("/api/library/folders", json={"folders": ["C:/x"], "download": "C:/x", "rev": 0}, headers={"X-Oly-Client": ""})
    assert r.status_code == 403


def _video(dst: Path, sample: Path, name="clip.mp4"):
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy(sample, dst / name)
    return dst / name


def test_scan_indexes_several_folders_in_place_and_is_idempotent(tmp_path, env, sample_mp4):
    dl, extra = tmp_path / "dl", tmp_path / "extra"
    dl.mkdir()
    _video(extra / "movies" / "deep", sample_mp4, "found.mp4")
    _video(dl / "uploads", sample_mp4, "up.mp4")
    assert save(env, [dl, extra], dl).status_code == 200
    r = env.post("/api/library/rescan").json()
    assert r["videos"] == 2 and r["unavailable"] == []
    paths = {v["title"] for v in env.get("/api/videos").json()}
    assert paths == {"found", "up"}
    with env.svc.db.connect() as c:
        stored = {row["file_path"] for row in c.execute("SELECT file_path FROM videos")}
    assert str((extra / "movies" / "deep" / "found.mp4").resolve()) in stored and "uploads/up.mp4" in stored
    assert env.post("/api/library/rescan").json()["videos"] == 0


def test_scan_skips_a_missing_folder_without_failing_or_deleting(tmp_path, env, sample_mp4):
    dl, usb = tmp_path / "dl", tmp_path / "usb"
    dl.mkdir()
    _video(usb, sample_mp4, "onusb.mp4")
    save(env, [dl, usb], dl)
    assert env.post("/api/library/rescan").json()["videos"] == 1
    shutil.rmtree(usb)  # unplugged
    f = folders(env)["folders"]
    assert [x["available"] for x in f] == [True, False] and f[1]["error"] == "missing"
    r = env.post("/api/library/rescan")
    assert r.status_code == 200 and r.json()["unavailable"][0]["error"] == "missing"
    assert len(env.get("/api/videos").json()) == 1  # the entry stays
    # saving while the drive is missing keeps it listed (only new folders must exist), removing it works too
    assert save(env, [dl, usb], dl).status_code == 200
    assert save(env, [dl], dl).status_code == 200


def test_new_unavailable_folder_cannot_be_added(tmp_path, env):
    dl = tmp_path / "dl"
    dl.mkdir()
    assert save(env, [dl, tmp_path / "nope"], dl).status_code == 422


def test_second_scan_while_one_runs_is_a_conflict_and_scan_keeps_its_list(tmp_path, env, sample_mp4, monkeypatch):
    dl, extra = tmp_path / "dl", tmp_path / "extra"
    dl.mkdir()
    _video(extra, sample_mp4)
    save(env, [dl, extra], dl)
    entered, release = threading.Event(), threading.Event()
    real = __import__("pardeh.services.rescan", fromlist=["x"])._scan_root

    def slow(lib, root, download, stats):
        entered.set()
        release.wait(10)
        real(lib, root, download, stats)

    monkeypatch.setattr("pardeh.services.rescan._scan_root", slow)
    out = {}
    t = threading.Thread(target=lambda: out.update(r=rescan(env.svc.lib)))
    t.start()
    assert entered.wait(10)
    assert env.post("/api/library/rescan").status_code == 409
    save(env, [dl], dl)  # list edited mid-scan: the running scan still finishes on its snapshot
    release.set()
    t.join()
    assert out["r"]["videos"] == 1


def test_download_in_flight_finishes_in_its_folder_after_the_download_folder_changes(tmp_path, env, sample_mp4):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    save(env, [a, b], a)
    started = env.svc.settings.storage_root()
    movie = _video(started / "videos" / "x", sample_mp4, "x.mp4")
    save(env, [a, b], b)  # the user switches while the file is being written
    stored = env.svc.lib.rel(movie)
    assert Path(stored).is_absolute()  # no longer under the download folder: kept absolute, not lost or crashing
    assert env.svc.lib.abs_path(stored) == movie.resolve()
    # a relative path stored earlier still resolves through the old folder
    assert env.svc.lib.abs_path("videos/x/x.mp4") == a.resolve() / "videos" / "x" / "x.mp4"


def test_unplugged_download_folder_is_a_clear_error_not_a_crash(tmp_path, env, monkeypatch):
    from pardeh.domain.errors import Unavailable
    env.svc.settings.update({"storage_root": str(tmp_path / "f.txt")})
    (tmp_path / "f.txt").write_text("a file where a folder should be")
    with pytest.raises(Unavailable):
        env.svc.settings.storage_root()
    assert env.get("/api/settings").status_code == 200 and env.get("/api/system").status_code == 200
    f = folders(env)["folders"][0]
    assert f["download"] and not f["available"]


def test_folder_keys_are_not_synced_between_devices():
    from pardeh.services.hub.mappers import SYNCED_SETTINGS
    assert {"storage_root", "library_folders", "library_rev"}.isdisjoint(SYNCED_SETTINGS)
