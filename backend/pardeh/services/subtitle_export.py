"""Subtitle files for download (SRT or VTT), optionally with the per-video sync offset applied.

The file is written under `<storage>/exports` with a random name and served once through `ExportFiles`.
"""
from __future__ import annotations

import secrets
from pathlib import Path

from ..domain.errors import Invalid
from ..domain.subtitles import Cue, shift_cues, to_srt, to_vtt
from .export_files import ExportFiles, safe_name
from .library import LANGS, Library
from .watching import Watching

FORMATS = ("srt", "vtt")


def render(cues: list[Cue], fmt: str) -> str:
    return to_srt(cues) if fmt == "srt" else to_vtt(cues)


class SubtitleExport:
    def __init__(self, lib: Library, watching: Watching, files: ExportFiles) -> None:
        self.lib, self.watching, self.files = lib, watching, files

    def build(self, video_id: int, lang: str, fmt: str, apply_offset: bool) -> tuple[Path, str]:
        """Write the track and return (path, download name). Unique file per call, so concurrent requests never clash."""
        if lang not in LANGS or fmt not in FORMATS:
            raise Invalid("Unsupported language or format")
        cues = self.lib.load_subtitle(video_id, lang)  # 404 when the video or track is missing
        if apply_offset:
            cues = shift_cues(cues, self.watching.offsets(video_id).get(lang, 0.0))
        out = self.files.inside(self.files.exports_dir() / f"sub-{secrets.token_hex(8)}.{fmt}")
        encoding = "utf-8-sig" if fmt == "srt" else "utf-8"  # a BOM makes Persian SRT open correctly in Windows players
        out.write_text(render(cues, fmt), encoding)
        return out, f"{safe_name(self.lib.raw_video(video_id)['title'])}.{lang}.{fmt}"
