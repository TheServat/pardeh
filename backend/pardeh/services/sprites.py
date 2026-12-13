"""Seek-bar preview sprites: generated lazily by ffmpeg on a background thread, cached on disk."""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Callable

from ..adapters.media import SPRITE_COLS, SPRITE_H, SPRITE_W, make_sprite, probe_duration, sprite_layout
from .library import Library

log = logging.getLogger(__name__)
RETRY_AFTER = 600.0  # a failed generation is not retried for ten minutes


class Sprites:
    def __init__(self, lib: Library, maker: Callable[[Path, Path, int, int], bool] = make_sprite) -> None:
        self.lib, self._maker = lib, maker
        self._running: set[int] = set()
        self._failed: dict[int, float] = {}
        self._lock = threading.Lock()
        self._one_at_a_time = threading.Semaphore(1)  # ffmpeg is heavy: never run two sprites together

    def path(self, video_id: int) -> Path:
        return self.lib.settings.storage_root() / "sprites" / f"{video_id}.jpg"

    def info(self, video_id: int) -> dict:
        row = self.lib.raw_video(video_id)
        src = self.lib.abs_path(row["file_path"])
        if row["status"] != "ready" or src is None or not src.is_file():
            return {"status": "unavailable"}
        out = self.path(video_id)
        if out.is_file():
            return self._ready(row, src)
        with self._lock:
            failed_at = self._failed.get(video_id)
            if failed_at is not None and time.monotonic() - failed_at < RETRY_AFTER:
                return {"status": "unavailable"}
            if video_id not in self._running:  # single flight per video
                self._running.add(video_id)
                threading.Thread(target=self._build, args=(video_id,), daemon=True, name=f"sprite-{video_id}").start()
        return {"status": "pending"}

    def _layout(self, row, src: Path) -> tuple[int, int, int]:
        return sprite_layout(row["duration"] or probe_duration(src))

    def _ready(self, row, src: Path) -> dict:
        interval, count, rows = self._layout(row, src)
        return {"status": "ready", "url": f"/api/videos/{row['id']}/sprite.jpg", "interval": interval, "count": count,
                "cols": SPRITE_COLS, "rows": rows, "tile_w": SPRITE_W, "tile_h": SPRITE_H}

    def _build(self, video_id: int) -> None:
        try:
            row = self.lib.raw_video(video_id)
            src = self.lib.abs_path(row["file_path"])
            interval, _, rows = self._layout(row, src)
            with self._one_at_a_time:
                ok = self._maker(src, self.path(video_id), interval, rows)
            if not ok:
                self._failed[video_id] = time.monotonic()
        except Exception:  # video deleted meanwhile, disk errors...
            log.exception("sprite generation failed for video %s", video_id)
            self._failed[video_id] = time.monotonic()
        finally:
            with self._lock:
                self._running.discard(video_id)
