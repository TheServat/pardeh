"""Edit the text of one subtitle cue and save it back as the same track (the original file is kept once)."""
from __future__ import annotations

import re
import shutil
import threading

from ..domain.errors import Conflict, Invalid, NotFound
from ..domain.subtitles import Cue
from .library import Library

MAX_TEXT = 2000


def clean_text(text: str) -> str:
    """A blank line would end the cue in WebVTT and `-->` would start a new one, so neither may survive."""
    text = re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n", text.replace("\r\n", "\n").replace("\r", "\n")).strip()
    text = text.replace("-->", "->")
    if not text or len(text) > MAX_TEXT:
        raise Invalid("Cue text must be 1-2000 characters")
    return text


class CueEditor:
    def __init__(self, lib: Library) -> None:
        self.lib = lib
        self._locks: dict[tuple[int, str], threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock(self, key: tuple[int, str]) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def edit(self, video_id: int, lang: str, index: int, text: str, expected: str | None) -> list[Cue]:
        """Serialised per track; `expected` is the text the user saw, so an edit made on stale data is rejected."""
        text = clean_text(text)
        with self._lock((video_id, lang)):
            info = self.lib.subtitle_info(video_id, lang)
            if info is None:
                raise NotFound("Subtitle not found")
            cues = self.lib.load_subtitle(video_id, lang)
            if not 0 <= index < len(cues):
                raise NotFound("Cue not found")
            if expected is not None and cues[index].text != expected:
                raise Conflict("The cue changed in the meantime")
            if cues[index].text == text:
                return cues  # idempotent
            src = self.lib.subtitle_file(video_id, lang)
            backup = src.with_name(f"{lang}.orig.vtt")
            if not backup.exists():  # keep the very first version, never overwrite it
                shutil.copy2(src, backup)
            cues[index] = Cue(cues[index].start, cues[index].end, text)
            self.lib.save_subtitle(video_id, lang, "edited", cues, info["provider"])
            return cues
