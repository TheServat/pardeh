"""A newer yt-dlp than the one bundled in the frozen app, kept in the user's data folder and preferred at import time.

Layout under `<data>/ytdlp/`:
  current.json          the pointer (written atomically; the only file that decides which version is active)
  versions/<name>/      one unpacked release: `yt_dlp/` and, when its pinned challenge solver differs from the bundled one, `yt_dlp_ejs/`

Why a finder: PyInstaller puts its FrozenImporter (the bundled copy, by module name) before the normal path finder, so
putting a folder on `sys.path` would never win. `OverrideFinder` goes to the very front of `sys.meta_path` and answers for
`yt_dlp`, `yt_dlp_ejs` and everything below them, so the bundled copy is never mixed with the override. If anything in the
override fails to import, `activate` removes the finder, forgets the half-loaded modules, marks the version bad in the pointer
and the bundled copy keeps working: an update can never stop the engine from starting.
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.metadata
import json
import logging
import os
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from types import ModuleType

log = logging.getLogger("pardeh.ytdlp.override")

PACKAGES = ("yt_dlp", "yt_dlp_ejs")  # top-level packages a release directory may provide
_FORGET = (*PACKAGES, "yt_dlp_plugins", "bgutil_ytdlp_pot_provider")  # purged together on a reload (plugins subclass yt-dlp's classes)
POINTER = "current.json"
VERSIONS = "versions"


@dataclass(frozen=True)
class Pointer:
    version: str = ""
    dir: str = ""  # folder name under versions/
    previous_dir: str = ""  # kept for rollback; also protected from garbage collection
    previous_version: str = ""
    bad: bool = False  # the override failed to import at startup: ignored until a newer release replaces it
    reason: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    """yt-dlp versions are dotted numbers (2026.12.12 or 2026.12.12.123456); anything else sorts lowest."""
    try:
        return tuple(int(p) for p in text.split("."))
    except ValueError:
        return ()


def bundled_version(dist: str) -> str:
    """Version of the copy shipped with the app (distribution metadata is collected into the bundle), '' when unknown."""
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return ""


def read_pointer(root: Path) -> Pointer | None:
    try:
        raw = json.loads((root / POINTER).read_text("utf-8"))
        known = {k: raw[k] for k in Pointer.__dataclass_fields__ if k in raw}
        ptr = Pointer(**known)
    except (OSError, ValueError, TypeError):
        return None
    if not ptr.dir or "/" in ptr.dir or "\\" in ptr.dir or ptr.dir.startswith("."):
        return None  # never follow a pointer out of the versions folder
    return ptr


def write_pointer(root: Path, ptr: Pointer) -> None:
    """Atomic: a crash leaves either the old pointer or the new one, never a torn file."""
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f"{POINTER}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(asdict(ptr)), "utf-8")
    os.replace(tmp, root / POINTER)


def version_dir(root: Path, name: str) -> Path:
    return root / VERSIONS / name


class OverrideFinder(importlib.abc.MetaPathFinder):
    """Resolves `yt_dlp*` (and `yt_dlp_ejs*` when the release brings it) from one release directory, ahead of the frozen importer."""

    def __init__(self, release: Path) -> None:
        self.release = release
        self.owned = frozenset(p for p in PACKAGES if (release / p).is_dir())

    def find_spec(self, fullname: str, path=None, target: ModuleType | None = None):
        top = fullname.partition(".")[0]
        if top not in self.owned:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, [str(self.release)] if fullname == top else path)
        if spec is None:
            # Missing from the override: do not let the bundled copy fill the gap (that would mix two versions).
            raise ModuleNotFoundError(f"No module named {fullname!r} in the updated downloader", name=fullname)
        return spec


def _finders() -> list[OverrideFinder]:
    return [f for f in sys.meta_path if isinstance(f, OverrideFinder)]


def install_finder(release: Path) -> OverrideFinder:
    uninstall_finder()
    finder = OverrideFinder(release)
    sys.meta_path.insert(0, finder)
    importlib.invalidate_caches()
    return finder


def uninstall_finder() -> None:
    for f in _finders():
        sys.meta_path.remove(f)


def forget_modules() -> None:
    """Drop every loaded yt-dlp module (and its plugins) so the next import resolves again; yt-dlp's own plugin finder goes too."""
    for name in [m for m in sys.modules if m.partition(".")[0] in _FORGET]:
        del sys.modules[name]
    sys.meta_path[:] = [f for f in sys.meta_path if not type(f).__module__.startswith("yt_dlp")]
    importlib.invalidate_caches()


@dataclass(frozen=True)
class Active:
    source: str  # bundled | updated
    version: str
    release: str = ""  # directory name when updated
    note: str = ""  # why the override was not used (bad | superseded | missing), empty when fine


class Override:
    """Owns which yt-dlp the process uses. `activate` is the only place that switches it; callers serialise it (see YtDlpDownloader)."""

    def __init__(self, root: Path | None) -> None:
        self.root = root
        self._lock = threading.RLock()
        self.active = Active("bundled", "")

    def pointer(self) -> Pointer | None:
        return read_pointer(self.root) if self.root else None

    def activate(self) -> Active:
        """Choose and load yt-dlp. Never raises: any problem with the override falls back to the bundled copy."""
        with self._lock:
            uninstall_finder()
            forget_modules()
            ptr = self.pointer()
            self.active = self._try(ptr)
            return self.active

    def _try(self, ptr: Pointer | None) -> Active:
        bundled = bundled_version("yt-dlp")
        if ptr is None or not self.root:
            return Active("bundled", self._load_bundled())
        if ptr.bad:
            return Active("bundled", self._load_bundled(), note="bad")
        release = version_dir(self.root, ptr.dir)
        if not (release / "yt_dlp" / "version.py").is_file():
            return Active("bundled", self._load_bundled(), note="missing")
        if bundled and parse_version(bundled) >= parse_version(ptr.version):
            return Active("bundled", self._load_bundled(), note="superseded")  # a newer Pisheyar release bundles at least this version
        install_finder(release)
        try:
            mod = importlib.import_module("yt_dlp")  # the whole package: a broken release fails here, not in the middle of a download
            ver = importlib.import_module("yt_dlp.version").__version__
            if not str(getattr(mod, "__file__", "")).startswith(str(release)):
                raise ImportError("the override was not the copy that got imported")
            if ver != ptr.version:
                raise ImportError(f"expected {ptr.version}, found {ver}")
        except Exception as e:  # noqa: BLE001 - whatever a broken release throws, the app must still start
            log.error("updated downloader %s failed to load, using the bundled one: %s", ptr.version, e)
            uninstall_finder()
            forget_modules()
            self._mark_bad(ptr, f"{type(e).__name__}: {e}"[:300])
            return Active("bundled", self._load_bundled(), note="bad")
        return Active("updated", ptr.version, ptr.dir)

    @staticmethod
    def _load_bundled() -> str:
        try:
            return importlib.import_module("yt_dlp.version").__version__
        except Exception as e:  # noqa: BLE001 - reported as an unknown version; the downloader will error on use
            log.error("bundled downloader failed to load: %s", e)
            return ""

    def _mark_bad(self, ptr: Pointer, reason: str) -> None:
        try:
            assert self.root is not None
            write_pointer(self.root, Pointer(**{**asdict(ptr), "bad": True, "reason": reason}))
        except OSError as e:
            log.warning("could not record the failed downloader update: %s", e)
