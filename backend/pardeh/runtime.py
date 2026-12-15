"""Where bundled helpers live (frozen app) and how they are found: bundled copy first, then PATH."""
from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

# Deliberately NOT renamed with the product (now Pisheyar): it names the user's data folder (%APPDATA%\Oly), so a rename would hide
# every existing library.
APP_NAME = "Oly"
LEGACY_APP_NAME = "Pardeh"  # the data folder name before the product was renamed

log = logging.getLogger("pardeh.runtime")


def env(name: str, default: str = "") -> str:
    """Setting from the environment: OLY_<name> wins, PARDEH_<name> is the original (still supported) spelling."""
    return os.environ.get(f"OLY_{name}") or os.environ.get(f"PARDEH_{name}") or default


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """Folder of the frozen sidecar (onedir); for a source run, the backend venv's script folder."""
    return Path(sys.executable).parent


def bundled_tool_dirs() -> list[Path]:
    """Directories searched before PATH: PARDEH_FFMPEG_DIR, <bundle>/ffmpeg, <bundle>/tools (deno), <bundle>/llama (llama-server) and <bundle>/tinyasr (speech helper)."""
    dirs: list[Path] = []
    if override := env("FFMPEG_DIR"):
        dirs.append(Path(override))
    root = bundle_dir()
    dirs += [root / "ffmpeg", root / "tools", root / "llama", root / "tinyasr", root]
    return [d for d in dirs if d.is_dir()]


def prepend_tool_dirs() -> None:
    """Put bundled ffmpeg/ffprobe/deno first on PATH so every subprocess and shutil.which finds them (child processes inherit it)."""
    current = os.environ.get("PATH", "").split(os.pathsep)
    extra = [str(d) for d in bundled_tool_dirs() if str(d) not in current]
    if extra:
        os.environ["PATH"] = os.pathsep.join([*extra, *current])


def default_data_dir() -> Path:
    """OS application-data folder (never inside the install directory)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_NAME


def resolve_data_dir() -> Path:
    """Default data folder (`Oly`); a previous `Pardeh` folder is copied over once, never deleted."""
    target = default_data_dir()
    migrate_legacy_data(target, target.with_name(LEGACY_APP_NAME))
    return target


def migrate_legacy_data(target: Path, legacy: Path) -> bool:
    """Copy `legacy` to `target` when only the old folder exists. Idempotent and crash-safe: the copy is made next to
    the target under a temporary name and renamed into place, so `target` either does not exist or is complete.
    Returns True when a copy was made."""
    if target.exists() or not legacy.is_dir():
        return False
    staging = target.with_name(target.name + ".migrating")
    try:
        shutil.rmtree(staging, ignore_errors=True)  # leftover of an interrupted earlier attempt (our own temp copy)
        log.info("copying data from %s to %s (the old folder is kept)", legacy, target)
        shutil.copytree(legacy, staging)
        staging.rename(target)
    except OSError as err:
        log.error("could not migrate data from %s: %s; starting with %s", legacy, err, target)
        shutil.rmtree(staging, ignore_errors=True)
        return False
    return True
