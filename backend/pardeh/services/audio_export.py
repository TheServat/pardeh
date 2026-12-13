"""MP3 of a video's sound track: ffmpeg in a background job, cached under `<storage>/audio/<id>.mp3`."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..adapters.ffrun import run_ffmpeg
from ..domain.errors import Invalid
from .export_files import ExportFiles
from .jobs import JobContext, JobQueue
from .library import Library


class Mp3Export:
    KIND = "export_mp3"

    def __init__(self, lib: Library, files: ExportFiles, queue: JobQueue) -> None:
        self.lib, self.files, self.queue = lib, files, queue
        queue.LANE_OF[self.KIND] = "media"
        queue.handlers[self.KIND] = self.run

    def path(self, video_id: int) -> Path:
        return self.files.audio_dir() / f"{video_id}.mp3"

    def submit(self, video_id: int) -> dict[str, Any]:
        v = self.lib.raw_video(video_id)
        job, _ = self.queue.enqueue(self.KIND, f"export:mp3:{video_id}", {"video_id": video_id}, v["title"])  # idempotent per video
        return job

    def run(self, ctx: JobContext) -> None:
        vid = int(ctx.payload["video_id"])
        row = self.lib.raw_video(vid)
        src = self.lib.abs_path(row["file_path"])
        if src is None or not src.is_file():
            raise Invalid("Video file not available")
        out = self.path(vid)
        if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
            return  # cached: nothing to do
        tmp = out.with_suffix(".part.mp3")
        try:
            dur = float(row["duration"] or 0)
            run_ffmpeg(["-i", str(src), "-vn", "-map", "0:a:0", "-c:a", "libmp3lame", "-q:a", "4", str(tmp)],
                       timeout=max(600.0, dur * 2), cancel=ctx.cancel, duration=dur, progress=lambda f: ctx.progress(f, "encoding"))
            os.replace(tmp, out)  # readers never see a half-written file
        finally:
            tmp.unlink(missing_ok=True)
