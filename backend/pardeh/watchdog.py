"""Exit when the desktop shell that started us is gone (covers a shell crash on macOS/Linux; Windows uses a job object)."""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
from typing import Callable

from .runtime import env

log = logging.getLogger("pardeh.watchdog")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)  # signal 0 only checks existence
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def watch_parent(request_exit: Callable[[], None], interval: float = 2.0) -> None:
    """Start a daemon thread when PARDEH_PARENT_PID is set; `request_exit` asks the server to shut down gracefully."""
    raw = env("PARENT_PID")
    if not raw.isdigit() or sys.platform == "win32":
        return
    pid = int(raw)

    def loop() -> None:
        while _alive(pid):
            time.sleep(interval)
        log.warning("parent process %s is gone; shutting down", pid)
        request_exit()
        time.sleep(10)
        os._exit(0)  # graceful exit did not finish in time

    threading.Thread(target=loop, name="parent-watchdog", daemon=True).start()
