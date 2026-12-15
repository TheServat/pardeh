"""The library folder list: one download folder plus any number of scan folders.

* The download folder (`Settings.storage_root`) receives new downloads, uploads, thumbnails, exports; it is the only folder
  Pisheyar writes to or deletes from. Every other folder is read-only for Pisheyar: rescans index its video files in place.
* A save replaces the whole list at once and must name the revision it was made from (`rev`). Two quick saves, two tabs or
  a stale screen therefore never interleave: the check and the write happen under the settings lock (compare-and-set), the
  loser gets a 409 with the current list.
* Nested folders are REJECTED (a folder inside another one would be scanned twice); the message names the covering folder.
* A folder that is already saved but currently missing (unplugged drive) stays listed and is reported as unavailable; only
  folders being added are required to exist. Scans skip unavailable folders and never delete library entries.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..domain.errors import Conflict, Invalid, Unavailable
from .settings import Settings, SettingsStore

MAX_FOLDERS = 16
MAX_PATH_LEN = 1000


class FolderError(Invalid):
    """`<code>:<path>`; the UI maps the code to a message (folder_relative, folder_missing, folder_not_dir, folder_unreadable,
    folder_not_writable, folder_nested, folder_duplicate, folder_empty, folder_too_many, download_not_listed)."""

    def __init__(self, code: str, path: str = "") -> None:
        super().__init__(f"{code}:{path}" if path else code)
        self.code = code


@dataclass(frozen=True)
class FolderInfo:
    path: str
    download: bool
    available: bool
    writable: bool
    free: int | None
    total: int | None
    error: str  # "" or a code: missing, not_dir, unreadable, not_writable


def key(p: Path | str) -> str:
    """Identity of a folder: normalised, and case-insensitive on Windows (os.path.normcase)."""
    return os.path.normcase(os.path.normpath(str(p)))


def _inside(child: str, parent: str) -> bool:
    return child != parent and child.startswith(parent.rstrip("\\/") + os.sep)


def is_absolute(raw: str) -> bool:
    p = Path(raw)
    return p.is_absolute() and bool(p.anchor)  # "\\foo" has no drive on Windows: not absolute


def _can_write(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def inspect(path: Path, download: bool) -> FolderInfo:
    err = ""
    if not path.exists():
        err = "missing"
    elif not path.is_dir():
        err = "not_dir"
    elif not os.access(path, os.R_OK) or not _listable(path):
        err = "unreadable"
    writable = err == "" and _can_write(path)
    if err == "" and download and not writable:
        err = "not_writable"
    free = total = None
    if err in ("", "not_writable"):
        try:
            u = shutil.disk_usage(path)
            free, total = u.free, u.total
        except OSError:
            pass
    return FolderInfo(str(path), download, err == "", writable, free, total, err)


def _listable(path: Path) -> bool:
    try:
        next(os.scandir(path), None)
        return True
    except OSError:
        return False


class LibraryFolders:
    def __init__(self, settings: SettingsStore) -> None:
        self._settings = settings

    # ---- read ----------------------------------------------------------
    def listing(self) -> dict:
        s = self._settings.get()
        if not s.storage_root.strip():  # the default folder is created on first use; do it now so it is not shown as missing
            try:
                self._settings.storage_root()
            except Unavailable:
                pass
        roots = self._settings.library_roots()
        return {"rev": s.library_rev, "folders": [inspect(p, i == 0).__dict__ for i, p in enumerate(roots)]}

    def scan_roots(self) -> tuple[list[Path], list[FolderInfo]]:
        """Snapshot for one scan: (usable folders, skipped ones with the reason). The scan keeps this snapshot even when the
        list is edited meanwhile, so it completes on the list it started with."""
        usable: list[Path] = []
        skipped: list[FolderInfo] = []
        for p in self._settings.library_roots():
            info = inspect(p, False)  # scanning only needs to read; a read-only download folder is still scannable
            if info.available:
                usable.append(p.resolve())
            else:
                skipped.append(info)
        return usable, skipped

    # ---- write ---------------------------------------------------------
    def save(self, folders: list[str], download: str, rev: int, create: bool = False) -> dict:
        if not folders:
            raise FolderError("folder_empty")
        if len(folders) > MAX_FOLDERS:
            raise FolderError("folder_too_many")
        resolved: dict[str, Path] = {}
        for raw in folders + [download]:
            raw = (raw or "").strip()
            if not raw or len(raw) > MAX_PATH_LEN or "\0" in raw or not is_absolute(raw):
                raise FolderError("folder_relative", raw[:200])
            p = Path(raw).resolve(strict=False)
            resolved.setdefault(key(p), p)
        dl = resolved[key(Path(download.strip()).resolve(strict=False))]
        listed = {key(Path(f.strip()).resolve(strict=False)) for f in folders}
        if key(dl) not in listed:
            raise FolderError("download_not_listed", str(dl))
        if len(listed) != len(folders):
            raise FolderError("folder_duplicate")  # the UI never sends duplicates; refuse rather than guess
        keys = sorted(listed)
        for a in keys:
            for b in keys:
                if _inside(a, b):
                    raise FolderError("folder_nested", str(resolved[a]))

        current = {key(p) for p in self._settings.library_roots()}
        to_create = False
        for k in keys:
            p = resolved[k]
            is_dl = k == key(dl)
            if k in current and not (is_dl and k != key(self._settings.download_path())):
                continue  # already saved: stays even when it is unavailable right now (unplugged drive)
            info = inspect(p, is_dl)
            if info.error == "missing" and is_dl and create:
                to_create = True
            elif info.error:
                raise FolderError("folder_" + info.error, str(p))
        if to_create:
            try:
                dl.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                raise FolderError("folder_not_writable", str(dl)) from e
            if not _can_write(dl):
                raise FolderError("folder_not_writable", str(dl))

        default = self._settings._cfg.default_media_root  # noqa: SLF001 (same package; keeps "" = default for fresh installs)
        extras = [str(resolved[k]) for k in keys if k != key(dl)]
        patch = {"storage_root": "" if key(dl) == key(default) else str(dl), "library_folders": extras, "library_rev": rev + 1}

        def check(cur: Settings) -> None:
            if cur.library_rev != rev:
                raise Conflict("folders_changed")  # someone saved first: the caller reloads and retries on the new list

        self._settings.update(patch, check=check)
        return self.listing()

    # ---- helpers for callers ---------------------------------------------
    def open_in_file_manager(self, path: str) -> None:
        """Only a folder of the current list can be opened (the caller is checked for desktop mode and loopback)."""
        if key(Path(path)) not in {key(p) for p in self._settings.library_roots()} or not Path(path).is_dir():
            raise FolderError("folder_missing", path[:200])
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606 (a configured, existing directory)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
