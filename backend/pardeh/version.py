"""Single source of truth for the version: the VERSION file at the repo root (bundled next to the code when frozen)."""
from __future__ import annotations

import sys
from pathlib import Path


def _version_file() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "VERSION"
    return Path(__file__).resolve().parents[2] / "VERSION"


def read_version() -> str:
    try:
        return _version_file().read_text("utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


__version__ = read_version()
