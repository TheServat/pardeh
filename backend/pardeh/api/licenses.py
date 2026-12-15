"""Licence information for Settings > About: the app licence, the source offer and the third-party notices."""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter

from .. import brand, runtime

log = logging.getLogger("pardeh.licenses")
LICENSE_ID = "GPL-3.0-or-later"
COPYRIGHT = "Copyright (c) 2026 Sajjad Servatjoo"
TEXTS_MARKER = "\n## Licence texts"  # the installer file appends every licence text after this heading
MAX_BYTES = 400_000


def _root() -> Path:
    """Frozen app: next to the engine (build_sidecar.py copies the files there). Source run: the repository root."""
    return runtime.bundle_dir() if runtime.is_frozen() else Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def _notices() -> str:
    try:
        text = (_root() / "THIRD_PARTY_NOTICES.md").read_text("utf-8", errors="replace")
    except OSError:
        log.warning("THIRD_PARTY_NOTICES.md not found")
        return ""
    return text.split(TEXTS_MARKER, 1)[0][:MAX_BYTES]


def build_router() -> APIRouter:
    r = APIRouter(prefix="/api")

    @r.get("/licenses")
    def licenses() -> dict[str, object]:
        return {"license": LICENSE_ID, "copyright": COPYRIGHT, "source": brand.LINKS["repo"],
                "license_url": "https://www.gnu.org/licenses/gpl-3.0.html", "notices": _notices()}

    return r
