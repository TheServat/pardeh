"""Run ffmpeg with a hard timeout, cancellation and optional real progress (fixed argv, no shell)."""
from __future__ import annotations

import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from ..domain.errors import Cancelled


class MediaError(RuntimeError):
    pass


def _last_seconds(progress_file: Path) -> float:
    """Newest `out_time_us` value of an ffmpeg `-progress` file (0 when there is none yet)."""
    try:
        for line in reversed(progress_file.read_text("utf-8", errors="ignore").splitlines()):
            if line.startswith("out_time_us=") and line[12:].lstrip("-").isdigit():
                return max(0, int(line[12:])) / 1_000_000
    except OSError:
        pass
    return 0.0


def run_ffmpeg(args: list[str], timeout: float, cancel: threading.Event | None = None,
               duration: float = 0.0, progress: Callable[[float], None] | None = None) -> None:
    """`args` are the ffmpeg arguments without the binary. Kills the process on timeout or cancel."""
    with tempfile.TemporaryDirectory(prefix="pardeh-ff-", ignore_cleanup_errors=True) as tmp:
        prog = Path(tmp) / "progress.txt"
        err = Path(tmp) / "stderr.txt"
        argv = ["ffmpeg", "-y", "-v", "error", "-nostdin", "-progress", str(prog), "-nostats", *args]
        with err.open("wb") as ef:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=ef)
            deadline = time.monotonic() + timeout
            try:
                while proc.poll() is None:
                    if cancel is not None and cancel.is_set():
                        proc.kill()
                        raise Cancelled()
                    if time.monotonic() > deadline:
                        proc.kill()
                        raise MediaError("ffmpeg timed out")
                    if progress and duration > 0:
                        progress(min(_last_seconds(prog) / duration, 0.99))
                    time.sleep(0.2)
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
        if proc.returncode != 0:
            raise MediaError(err.read_text("utf-8", errors="ignore")[-300:] or f"ffmpeg exited with {proc.returncode}")
