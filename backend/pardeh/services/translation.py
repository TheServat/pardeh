"""Batch subtitle translation: keeps timing, adds context, validates counts, retries, resumes."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable

from ..adapters.translators import TranslationError, Translator
from ..domain.errors import Cancelled
from ..domain.subtitles import Cue

ProgressCb = Callable[[float, str], None]
CONTEXT_CUES = 3
MAX_ATTEMPTS = 3


def _fingerprint(cues: list[Cue], batch: int) -> str:
    h = hashlib.sha256(str(batch).encode())
    for c in cues:
        h.update(c.text.encode())
    return h.hexdigest()[:16]


def _translate_range(tr: Translator, cues: list[Cue], lo: int, hi: int, src: str, dst: str,
                     sleep: Callable[[float], None], cancel: threading.Event) -> list[str]:
    """Translate cues[lo:hi]; on repeated failure or count mismatch split the range in halves."""
    lines = [c.text for c in cues[lo:hi]]
    before = [c.text for c in cues[max(0, lo - CONTEXT_CUES):lo]]
    after = [c.text for c in cues[hi:hi + CONTEXT_CUES]]
    last: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        if cancel.is_set():
            raise Cancelled()
        try:
            out = tr.translate(lines, before, after, src, dst)
            if len(out) == len(lines):
                return out
            last = TranslationError(f"expected {len(lines)} lines, got {len(out)}")
        except TranslationError as e:
            last = e
        sleep(min(2 ** attempt, 8) * 0.5)
    if hi - lo > 1:  # smaller batches are easier for the model to keep aligned
        mid = (lo + hi) // 2
        return (_translate_range(tr, cues, lo, mid, src, dst, sleep, cancel)
                + _translate_range(tr, cues, mid, hi, src, dst, sleep, cancel))
    raise TranslationError(f"Could not translate cue {lo + 1}: {last}")


def translate_cues(cues: list[Cue], tr: Translator, src: str, dst: str, batch_size: int, checkpoint: Path,
                   progress: ProgressCb, cancel: threading.Event, sleep: Callable[[float], None] = time.sleep) -> list[Cue]:
    fp = _fingerprint(cues, batch_size)
    done: dict[str, list[str]] = {}
    try:
        saved = json.loads(checkpoint.read_text("utf-8"))
        if saved.get("fp") == fp:
            done = saved["done"]
    except (OSError, ValueError, KeyError):
        pass
    result: list[str] = []
    total_batches = -(-len(cues) // batch_size)
    for lo in range(0, len(cues), batch_size):
        hi = min(lo + batch_size, len(cues))
        key = str(lo)
        if key not in done or len(done[key]) != hi - lo:
            bi = lo // batch_size
            if hasattr(tr, "sub_progress"):  # token-level progress inside the batch
                tr.sub_progress = lambda f, bi=bi: progress((bi + f) / total_batches, f"batch {bi + 1}/{total_batches}")
            done[key] = _translate_range(tr, cues, lo, hi, src, dst, sleep, cancel)
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            tmp = checkpoint.with_suffix(".tmp")
            tmp.write_text(json.dumps({"fp": fp, "done": done}, ensure_ascii=False), "utf-8")
            os.replace(tmp, checkpoint)
        result += done[key]
        progress((lo // batch_size + 1) / total_batches, f"batch {lo // batch_size + 1}/{total_batches}")
    checkpoint.unlink(missing_ok=True)
    return [Cue(c.start, c.end, t.strip() or c.text) for c, t in zip(cues, result, strict=True)]
