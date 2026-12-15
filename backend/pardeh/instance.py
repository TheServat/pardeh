"""One engine per data folder.

Two engines on the same data folder would both run the job queue (the second one's startup recovery requeues the first one's
running jobs), the Hub scheduler, the model downloads and the SQLite writers. The engine therefore takes an exclusive,
non-blocking OS lock on `<data>/engine.lock` for its whole life. The lock is released by the OS when the process ends, even
after a crash, so there is never a stale lock to clean up. The file also holds the pid and port of the owner, for the message.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import IO

EXIT_ALREADY_RUNNING = 73  # the desktop shell and the stdio launcher recognise this exit code
_held: IO[bytes] | None = None  # kept referenced for the life of the process


class AlreadyRunning(Exception):
    def __init__(self, owner: str) -> None:
        super().__init__(owner)
        self.owner = owner


def _lock(f: IO[bytes]) -> bool:
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(1 << 20)  # lock a byte far beyond the text, so the owner's pid stays readable by the loser
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def acquire(data_dir: Path, port: int) -> None:
    """Take the lock or raise AlreadyRunning. Idempotent within one process."""
    global _held
    if _held is not None:
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "engine.lock"
    f = open(path, "a+b")  # noqa: SIM115 (kept open on purpose)
    if not _lock(f):
        f.seek(0)
        owner = f.read(200).decode("utf-8", "replace").strip()
        f.close()
        raise AlreadyRunning(owner or "another process")
    f.seek(0)
    f.truncate()
    f.write(f"pid={os.getpid()} port={port}".encode())
    f.flush()
    _held = f
