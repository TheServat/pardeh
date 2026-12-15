"""Atomic file replacement that survives a concurrent reader on Windows.

`os.replace` is atomic everywhere, but on Windows it fails with PermissionError while another handle (a reader, an
antivirus scanner, the search indexer) has the destination open without delete sharing. Those handles are short-lived,
so a bounded retry with growing, jittered pauses turns the failure into a short wait. The total wait stays under
about two seconds; after that the error is raised so the caller can report it instead of hanging.
"""
from __future__ import annotations

import os
import random
import time
from pathlib import Path

_PAUSES = (0.01, 0.02, 0.04, 0.08, 0.12, 0.16, 0.2, 0.25, 0.3, 0.3, 0.3, 0.3)  # ~2.1 s at most (before jitter)


def replace_atomic(src: Path, dst: Path) -> None:
    for pause in _PAUSES:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(pause * (0.5 + random.random()))  # jitter: concurrent writers do not retry in lockstep
    os.replace(src, dst)  # last attempt: a persistent failure propagates


def read_text_retry(path: Path) -> str:
    """Read a file that another thread may be replacing. On Windows a read that races the rename can fail with
    PermissionError for a few milliseconds; retry briefly. A missing file raises FileNotFoundError at once."""
    for pause in _PAUSES[:6]:
        try:
            return path.read_text("utf-8")
        except PermissionError:
            time.sleep(pause * (0.5 + random.random()))
    return path.read_text("utf-8")
