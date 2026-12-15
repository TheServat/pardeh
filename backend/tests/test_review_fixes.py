"""Regression tests for the pre-release review fixes (atomic replace, library ownership, subtitles, import safety)."""
from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path

import pytest

from pardeh.adapters import privatefile
from pardeh.domain.errors import Invalid
from pardeh.domain.subtitles import Cue
from pardeh.services.library import create_unique, is_network_path, validate_import_path
from pardeh.services.rescan import rescan


def test_write_private_survives_concurrent_readers(tmp_path, monkeypatch):
    monkeypatch.setattr(privatefile, "_restrict_windows_acl", lambda p: None)
    target = tmp_path / "settings.json"
    privatefile.write_private(target, json.dumps({"a": 0}))
    stop = threading.Event()

    def reader():
        while not stop.is_set():
            try:
                target.read_text("utf-8")
            except OSError:
                pass
            time.sleep(0.001)  # a short-lived handle, like a real reader or an antivirus scan

    threads = [threading.Thread(target=reader) for _ in range(4)]
    [t.start() for t in threads]
    try:
        for i in range(40):
            privatefile.write_private(target, json.dumps({"a": i}))
    finally:
        stop.set()
        [t.join() for t in threads]
    assert json.loads(target.read_text("utf-8")) == {"a": 39}


def test_create_unique_never_reuses_a_name(tmp_path):
    paths = []
    for _ in range(3):
        p, f = create_unique(tmp_path, "clip.mp4")
        f.close()
        paths.append(p.name)
    assert paths == ["clip.mp4", "clip-1.mp4", "clip-2.mp4"]


@pytest.mark.parametrize("raw", ["\\\\host\\share\\a.mp4", "//host/share/a.mp4", "\\\\?\\UNC\\host\\share\\a.mp4", "\\\\.\\C:\\a.mp4"])
def test_unc_paths_are_refused_for_import(raw):
    assert is_network_path(raw)
    with pytest.raises(Invalid):
        validate_import_path(raw)


def test_import_copy_does_not_overwrite_an_upload(env, tmp_path, sample_mp4):
    src = tmp_path / "same.mp4"
    shutil.copy(sample_mp4, src)
    a = env.post("/api/videos/import", json={"path": str(src), "copy_file": True}).json()["id"]
    first = env.svc.lib.abs_path(env.svc.lib.raw_video(a)["file_path"])
    first.write_bytes(first.read_bytes() + b"x")
    size = first.stat().st_size
    b = env.post("/api/videos/import", json={"path": str(src), "copy_file": True}).json()["id"]
    second = env.svc.lib.abs_path(env.svc.lib.raw_video(b)["file_path"])
    assert first != second and first.stat().st_size == size


def test_delete_keeps_in_place_import_inside_download_folder(env, sample_mp4):
    lib = env.svc.lib
    inside = lib.settings.storage_root() / "mine.mp4"
    shutil.copy(sample_mp4, inside)
    vid = env.post("/api/videos/import", json={"path": str(inside)}).json()["id"]
    assert lib.raw_video(vid)["owned"] == 0
    env.delete(f"/api/videos/{vid}")
    assert inside.exists()
    up = tmp = inside.parent / "other.mp4"
    shutil.copy(sample_mp4, up)
    owned = env.post("/api/videos/import", json={"path": str(up), "copy_file": True}).json()["id"]
    path = lib.abs_path(lib.raw_video(owned)["file_path"])
    assert lib.raw_video(owned)["owned"] == 1 and path.exists()
    env.delete(f"/api/videos/{owned}")
    assert not path.exists()


def test_subtitles_are_written_only_to_the_download_folder(env, tmp_path, sample_mp4):
    lib = env.svc.lib
    scan = tmp_path / "scan"
    (scan / "subs" / "1").mkdir(parents=True)
    foreign = scan / "subs" / "1" / "en.vtt"
    foreign.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nforeign\n", "utf-8")
    env.svc.settings.update({"library_folders": [str(scan)]})
    vid = lib.add_local_video("x", 2.0, str(sample_mp4))
    assert vid == 1
    rescan(lib)  # must not attach another install's subs/<id> from a scan folder
    assert lib.subtitle_info(vid, "en") is None
    lib.save_subtitle(vid, "en", "uploaded", [Cue(0.0, 1.0, "mine")])
    assert foreign.read_text("utf-8").endswith("foreign\n")
    assert lib.subtitle_file(vid, "en").is_relative_to(lib.settings.storage_root())
    lib.delete_subtitle(vid, "en")
    assert foreign.exists()
