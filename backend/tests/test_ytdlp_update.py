"""Updating yt-dlp inside the installed app: import precedence, PyPI verification, atomic promote, rollback, single flight. No network."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import threading
import zipfile
from pathlib import Path

import httpx
import pytest

from pardeh.adapters import ytdlp_override as ov
from pardeh.adapters.ytdlp import YtDlpDownloader
from pardeh.services import ytdlp_update as up
from pardeh.services.ytdlp_update import UpdateError, YtdlpUpdater, run_selftest

NEW = "2099.1.1"
FAKE_INIT = "from .version import __version__\nclass YoutubeDL:\n    def __init__(self, opts=None): pass\n    def close(self): pass\n"
FAKE_EXT = "class _IE:\n    IE_NAME = 'youtube'\ndef gen_extractor_classes():\n    return [_IE]\n"


def fake_wheel(version: str = NEW, ejs_pin: str = "", init: str = FAKE_INIT, extra: dict[str, str] | None = None, pkg: str = "yt_dlp") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{pkg}/__init__.py", init if pkg == "yt_dlp" else "")
        if pkg == "yt_dlp":
            z.writestr("yt_dlp/version.py", f'__version__ = "{version}"\n')
            z.writestr("yt_dlp/extractor/__init__.py", FAKE_EXT)
        meta = "Metadata-Version: 2.1\nName: yt-dlp\n"
        if ejs_pin:
            meta += f"Requires-Dist: yt-dlp-ejs=={ejs_pin}; extra == 'default'\n"
        z.writestr(f"{pkg}-{version}.dist-info/METADATA", meta)
        for name, text in (extra or {}).items():
            z.writestr(name, text)
    return buf.getvalue()


def pypi_json(name: str, version: str, wheel: bytes, sha: str | None = None, requires_python: str = ">=3.11") -> dict:
    fn = f"{name.replace('-', '_')}-{version}-py3-none-any.whl"
    return {"info": {"version": version, "requires_python": requires_python},
            "urls": [{"packagetype": "bdist_wheel", "filename": fn, "size": len(wheel), "yanked": False,
                      "url": f"https://files.pythonhosted.org/packages/{fn}", "digests": {"sha256": sha or hashlib.sha256(wheel).hexdigest()}}]}


class Pypi:
    """MockTransport standing in for pypi.org and files.pythonhosted.org."""

    def __init__(self) -> None:
        self.routes: dict[str, bytes | dict] = {}
        self.calls: list[str] = []
        self.gate: threading.Event | None = None
        self.fail: Exception | None = None

    def add(self, name: str, version: str, wheel: bytes, sha: str | None = None, latest: bool = True) -> None:
        j = pypi_json(name, version, wheel, sha)
        self.routes[f"https://pypi.org/pypi/{name}/{version}/json"] = j
        if latest:
            self.routes[f"https://pypi.org/pypi/{name}/json"] = j
        self.routes[j["urls"][0]["url"]] = wheel

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        if self.gate:
            self.gate.wait(10)
        if self.fail:
            raise self.fail
        body = self.routes.get(url)
        if body is None:
            return httpx.Response(404)
        return httpx.Response(200, json=body) if isinstance(body, dict) else httpx.Response(200, content=body)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


class FakeDl:
    def __init__(self, version: str = "2026.12.12") -> None:
        self._v, self.reloads = version, 0

    def version(self): return self._v
    def bundled_version(self): return "2026.12.12"
    def source(self): return "bundled"
    def reload_when_idle(self):
        self.reloads += 1
        return True


@pytest.fixture
def isolated():
    """The real yt_dlp stays out of the way: modules and import hooks are restored after each test."""
    saved = {k: v for k, v in sys.modules.items() if k.partition(".")[0] in ov._FORGET}
    meta = list(sys.meta_path)
    ov.forget_modules()
    yield
    ov.forget_modules()
    sys.meta_path[:] = meta
    sys.modules.update(saved)


def updater(tmp_path, pypi: Pypi, selftest=lambda d, v: (True, "{}"), dl=None) -> YtdlpUpdater:
    return YtdlpUpdater(dl or FakeDl(), tmp_path / "ytdlp", True, transport=pypi.transport(), selftest=selftest, sleep=lambda s: None)


def run(u: YtdlpUpdater) -> dict:
    u.start()
    u.wait()
    return u.status()["job"]


# ---- import precedence ---------------------------------------------------------------------------------------------
class BundledLikeFinder:
    """Behaves like PyInstaller's FrozenImporter: serves yt_dlp by name from "the bundle" and ignores `path`."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def find_spec(self, fullname, path=None, target=None):
        import importlib.machinery
        if fullname.partition(".")[0] in ("yt_dlp", "yt_dlp_ejs"):
            return importlib.machinery.PathFinder.find_spec(fullname, [str(self.folder)] if "." not in fullname else [str(self.folder / "yt_dlp")])
        return None


def make_release(folder: Path, version: str, init: str = FAKE_INIT) -> Path:
    (folder / "yt_dlp" / "extractor").mkdir(parents=True)
    (folder / "yt_dlp" / "__init__.py").write_text(init)
    (folder / "yt_dlp" / "version.py").write_text(f'__version__ = "{version}"\n')
    (folder / "yt_dlp" / "extractor" / "__init__.py").write_text(FAKE_EXT)
    return folder


def test_override_wins_over_the_frozen_importer_and_never_mixes(tmp_path, isolated):
    import importlib
    bundled = make_release(tmp_path / "bundled", "1.0.0")
    (bundled / "yt_dlp" / "old_only.py").write_text("X = 1\n")  # exists only in the bundled copy
    sys.meta_path.insert(0, BundledLikeFinder(bundled))
    assert importlib.import_module("yt_dlp.version").__version__ == "1.0.0"
    ov.forget_modules()
    ov.install_finder(make_release(tmp_path / "new", NEW))
    assert importlib.import_module("yt_dlp.version").__version__ == NEW
    assert str(importlib.import_module("yt_dlp").__file__).startswith(str(tmp_path / "new"))
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("yt_dlp.old_only")  # the bundled module must not fill a gap in the override
    ov.uninstall_finder()
    ov.forget_modules()
    assert importlib.import_module("yt_dlp.version").__version__ == "1.0.0"  # without a valid override: the bundled copy


def test_startup_falls_back_to_bundled_and_marks_a_broken_override_bad(tmp_path, isolated):
    import importlib
    root = tmp_path / "ytdlp"
    make_release(root / "versions" / "r1", NEW, init="raise RuntimeError('broken release')\n")
    ov.write_pointer(root, ov.Pointer(version=NEW, dir="r1"))
    o = ov.Override(root)
    got = o.activate()
    assert got.source == "bundled" and got.note == "bad"
    assert ov.read_pointer(root).bad and "broken release" in ov.read_pointer(root).reason
    assert not [f for f in sys.meta_path if isinstance(f, ov.OverrideFinder)]  # no hook left behind
    assert importlib.import_module("yt_dlp.version").__version__ != NEW
    assert o.activate().note == "bad"  # the next start does not try it again


def test_a_pointer_cannot_leave_the_versions_folder(tmp_path):
    (tmp_path / "current.json").write_text(json.dumps({"version": "1", "dir": "../../evil"}))
    assert ov.read_pointer(tmp_path) is None
    (tmp_path / "current.json").write_text("{not json")
    assert ov.read_pointer(tmp_path) is None


def test_a_good_override_activates_and_a_newer_bundled_copy_supersedes_it(tmp_path, isolated):
    root = tmp_path / "ytdlp"
    make_release(root / "versions" / "r1", NEW)
    ov.write_pointer(root, ov.Pointer(version=NEW, dir="r1"))
    got = ov.Override(root).activate()
    assert (got.source, got.version, got.release) == ("updated", NEW, "r1")
    ov.write_pointer(root, ov.Pointer(version="2000.1.1", dir="r1"))  # older than the bundled 2026.x: ignored
    assert ov.Override(root).activate().note == "superseded"


# ---- the update itself ---------------------------------------------------------------------------------------------
def test_update_downloads_verifies_validates_and_promotes_atomically(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW, ejs_pin="0.9.1"))
    pypi.add("yt-dlp-ejs", "0.9.1", fake_wheel("0.9.1", pkg="yt_dlp_ejs"))
    seen = []
    dl = FakeDl()
    u = updater(tmp_path, pypi, selftest=lambda d, v: (seen.append((d, v)) or True, "{}"), dl=dl)
    job = run(u)
    assert (job["state"], job["outcome"], job["to"], job["applied"]) == ("done", "updated", NEW, True)
    ptr = ov.read_pointer(tmp_path / "ytdlp")
    release = ov.version_dir(tmp_path / "ytdlp", ptr.dir)
    assert ptr.version == NEW and (release / "yt_dlp" / "version.py").is_file() and (release / "yt_dlp_ejs" / "__init__.py").is_file()
    assert seen == [(release, NEW)] and dl.reloads == 1
    assert not list((tmp_path / "ytdlp").glob("staging-*"))
    assert u.status()["pending"] == NEW and u.status()["can_revert"]


def test_matching_bundled_ejs_is_not_downloaded_again(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW, ejs_pin=ov.bundled_version("yt-dlp-ejs") or "0.9.0"))
    run(updater(tmp_path, pypi))
    assert not any("yt-dlp-ejs" in c for c in pypi.calls)


def test_hash_mismatch_is_rejected_and_nothing_is_installed(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW), sha="0" * 64)
    job = run(updater(tmp_path, pypi, selftest=lambda d, v: pytest.fail("must not validate a file that failed the hash")))
    assert (job["state"], job["error"]) == ("failed", "ytd_hash_mismatch")
    assert ov.read_pointer(tmp_path / "ytdlp") is None and not (tmp_path / "ytdlp" / "versions").exists()


def test_failed_selftest_rolls_back_and_keeps_the_old_pointer(tmp_path):
    root = tmp_path / "ytdlp"
    make_release(root / "versions" / "old", "2050.1.1")
    ov.write_pointer(root, ov.Pointer(version="2050.1.1", dir="old"))
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW))
    dl = FakeDl("2050.1.1")
    job = run(updater(tmp_path, pypi, selftest=lambda d, v: (False, '{"ok": false}'), dl=dl))
    assert (job["state"], job["error"]) == ("failed", "ytd_validation_failed")
    assert ov.read_pointer(root).dir == "old" and [d.name for d in (root / "versions").iterdir()] == ["old"]
    assert dl.reloads == 0


def test_previous_release_is_kept_and_older_ones_are_collected(tmp_path):
    root = tmp_path / "ytdlp"
    pypi, dl = Pypi(), FakeDl()
    u = updater(tmp_path, pypi, dl=dl)
    for v in ("2099.1.1", "2099.2.2", "2099.3.3"):
        pypi.routes.clear()
        pypi.add("yt-dlp", v, fake_wheel(v))
        dl._v = "2026.12.12"
        assert run(u)["outcome"] == "updated"
    ptr = ov.read_pointer(root)
    assert ptr.version == "2099.3.3" and ptr.previous_version == "2099.2.2"
    assert sorted(d.name for d in (root / "versions").iterdir()) == sorted([ptr.dir, ptr.previous_dir])


def test_up_to_date_changes_nothing(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", "2026.12.12", fake_wheel("2026.12.12"))
    job = run(updater(tmp_path, pypi))
    assert (job["state"], job["outcome"]) == ("done", "current") and not (tmp_path / "ytdlp" / "versions").exists()


def test_single_flight_second_click_returns_the_running_job(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW))
    pypi.gate = threading.Event()
    u = updater(tmp_path, pypi)
    first = u.start()["job"]
    second = u.start()["job"]
    assert first["id"] == second["id"] and second["state"] == "running"
    pypi.gate.set()
    u.wait()
    assert u.status()["job"]["state"] == "done" and u.status()["job"]["id"] == first["id"]
    assert u.start()["job"]["id"] == first["id"] + 1  # a finished job does not block the next one
    u.wait()
    assert pypi.calls.count("https://pypi.org/pypi/yt-dlp/json") == 2  # one per job, not one per click


def test_network_failures_have_codes_and_are_retried_a_bounded_number_of_times(tmp_path):
    pypi = Pypi()
    pypi.fail = httpx.ConnectError("no route")
    job = run(updater(tmp_path, pypi))
    assert (job["state"], job["error"]) == ("failed", "ytd_offline") and len(pypi.calls) == up.ATTEMPTS
    pypi2 = Pypi()
    pypi2.fail = httpx.ReadTimeout("slow")
    assert run(updater(tmp_path, pypi2))["error"] == "ytd_pypi_unreachable"


def test_only_pure_python_wheels_are_accepted(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW))
    j = pypi.routes["https://pypi.org/pypi/yt-dlp/json"]
    j["urls"][0]["filename"] = "yt_dlp-2099.1.1-cp312-cp312-win_amd64.whl"
    assert run(updater(tmp_path, pypi))["error"] == "ytd_no_wheel"
    j["urls"][0].update(filename="yt_dlp-2099.1.1-py3-none-any.whl", url="https://evil.example/x.whl")
    assert run(updater(tmp_path, pypi))["error"] == "ytd_pypi_unreachable"  # files only from PyPI's file host


def test_unsafe_archives_are_refused(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW, extra={"yt_dlp/../../evil.py": "x"}))
    assert run(updater(tmp_path, pypi))["error"] == "ytd_bad_archive"
    buf = io.BytesIO(fake_wheel(NEW))
    with zipfile.ZipFile(buf, "a") as z:  # a symbolic link member
        link = zipfile.ZipInfo("yt_dlp/link")
        link.external_attr = 0o120777 << 16
        z.writestr(link, "/etc/passwd")
    pypi2 = Pypi()
    pypi2.add("yt-dlp", NEW, buf.getvalue())
    assert run(updater(tmp_path, pypi2))["error"] == "ytd_bad_archive"
    assert not (tmp_path / "evil.py").exists() and not list((tmp_path / "ytdlp").glob("staging-*"))


def test_check_reports_latest_and_shares_one_request(tmp_path):
    pypi = Pypi()
    pypi.add("yt-dlp", NEW, fake_wheel(NEW))
    u = updater(tmp_path, pypi)
    s = u.check()
    u.check()
    assert s["latest"] == NEW and s["update_available"] and pypi.calls.count("https://pypi.org/pypi/yt-dlp/json") == 1
    pypi.fail = httpx.ConnectError("x")
    u2 = updater(tmp_path, pypi)
    assert u2.check()["check_error"] == "ytd_offline"


def test_revert_goes_back_to_the_bundled_copy(tmp_path):
    root = tmp_path / "ytdlp"
    ov.write_pointer(root, ov.Pointer(version=NEW, dir="r1"))
    dl = FakeDl()
    u = updater(tmp_path, Pypi(), dl=dl)
    u.revert()
    assert not (root / ov.POINTER).exists() and dl.reloads == 1


# ---- the real validation process -----------------------------------------------------------------------------------
def test_selftest_accepts_a_good_release_and_rejects_broken_ones(tmp_path):
    good = make_release(tmp_path / "good", NEW)
    ok, msg = run_selftest(good, NEW)
    assert ok, msg
    assert not run_selftest(good, "1.2.3")[0]  # wrong version
    bad = make_release(tmp_path / "bad", NEW, init="raise RuntimeError('boom')\n")
    ok, msg = run_selftest(bad, NEW)
    assert not ok and "boom" in msg


# ---- swapping only when idle ---------------------------------------------------------------------------------------
def test_new_release_is_swapped_in_only_when_no_call_is_running(tmp_path):
    class Probe(ov.Override):
        n = 0

        def activate(self):
            Probe.n += 1
            self.active = ov.Active("updated", "v")
            return self.active

    d = YtDlpDownloader(tmp_path, use_override=True)
    d.override = Probe(tmp_path)
    with d._running():
        assert Probe.n == 1  # first use loads
        assert d.reload_when_idle() is False and d.pending()  # busy: the swap waits
        assert Probe.n == 1
    with d._running():
        assert Probe.n == 2  # applied at the start of the next call, after the running one ended
    assert not d.pending() and d.reload_when_idle() is True and Probe.n == 3
