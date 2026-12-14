"""MKV of a video with Persian and English soft subtitles: ffmpeg stream copy (no re-encode) in a background job."""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from ..adapters.ffrun import run_ffmpeg
from ..domain.errors import Invalid
from ..domain.subtitles import shift_cues, to_srt
from .export_files import ExportFiles
from .jobs import JobContext, JobQueue
from .library import Library
from .watching import Watching

# (our track names in order of preference, ISO 639-2 code, track title shown by players)
TRACKS = ((("fa", "fa-yt"), "fas", "فارسی"), (("en",), "eng", "English"))


class MkvExport:
    KIND = "export_mkv"

    def __init__(self, lib: Library, watching: Watching, files: ExportFiles, queue: JobQueue) -> None:
        self.lib, self.watching, self.files, self.queue = lib, watching, files, queue
        queue.LANE_OF[self.KIND] = "media"
        queue.handlers[self.KIND] = self.run

    def path(self, video_id: int) -> Path:
        return self.files.exports_dir() / f"mkv-{video_id}.mkv"

    def _tracks(self, video_id: int) -> list[tuple[str, str, str]]:
        """(our lang, language code, title) for the Persian and English track that exist (Persian own translation first)."""
        out = []
        for langs, code, title in TRACKS:
            have = next((lg for lg in langs if self.lib.subtitle_info(video_id, lg) is not None), None)
            if have:
                out.append((have, code, title))
        return out

    def submit(self, video_id: int) -> dict[str, Any]:
        v = self.lib.raw_video(video_id)
        if v["status"] != "ready" or not v["file_path"]:
            raise Invalid("Video file not available")
        if not self._tracks(video_id):
            raise Invalid("This video has no subtitles to embed")
        job, _ = self.queue.enqueue(self.KIND, f"export:mkv:{video_id}", {"video_id": video_id}, v["title"])  # one export per video at a time
        return job

    def run(self, ctx: JobContext) -> None:
        vid = int(ctx.payload["video_id"])
        row = self.lib.raw_video(vid)
        src = self.lib.abs_path(row["file_path"])
        if src is None or not src.is_file():
            raise Invalid("Video file not available")
        tracks = self._tracks(vid)
        if not tracks:
            raise Invalid("This video has no subtitles to embed")
        out = self.files.inside(self.path(vid))
        tmp = self.files.inside(out.with_name(f"mkv-{vid}.part.mkv"))
        work = self.files.inside(out.with_name(f"mkv-{vid}.work"))
        offsets = self.watching.offsets(vid)
        try:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            args = ["-i", str(src)]
            for n, (lang, _, _) in enumerate(tracks):  # the sync the user dialled in is baked into the embedded tracks
                f = work / f"{n}.srt"
                f.write_text(to_srt(shift_cues(self.lib.load_subtitle(vid, lang), offsets.get(lang, 0.0))), "utf-8")
                args += ["-i", str(f)]
            args += ["-map", "0:v", "-map", "0:a?"]
            for n in range(len(tracks)):
                args += ["-map", str(n + 1)]
            args += ["-c", "copy", "-c:s", "srt"]
            for n, (_, code, title) in enumerate(tracks):
                args += [f"-metadata:s:s:{n}", f"language={code}", f"-metadata:s:s:{n}", f"title={title}"]
            args += ["-f", "matroska", str(tmp)]
            dur = float(row["duration"] or 0)
            run_ffmpeg(args, timeout=max(900.0, dur * 2), cancel=ctx.cancel, duration=dur, progress=lambda f: ctx.progress(f, "muxing"))
            os.replace(tmp, out)  # readers never see a half-written file
        finally:
            tmp.unlink(missing_ok=True)  # also after a cancel or failure
            shutil.rmtree(work, ignore_errors=True)
