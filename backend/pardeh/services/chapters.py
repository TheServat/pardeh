"""Chapters: taken from YouTube when it has them, otherwise generated from the transcript on demand."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from ..adapters.db import Database
from ..adapters.llm import LlmError
from ..domain.errors import Cancelled, Invalid, NotFound
from ..domain.transcript import chunk_budget, chunk_transcript
from .jobs import JobContext, JobQueue
from .library import Library
from .llm_factory import LlmFactory
from .summaries import LANGS, OUT_NAME, load_transcript

log = logging.getLogger("pardeh.chapters")
MAX_CHAPTERS = 60
MIN_GAP = 10.0  # chapters closer than this are merged
SYSTEM = (
    "You split part of a video transcript into chapters. Each transcript line starts with a time marker like [03:25]. "
    "Return {n} chapters that mark real topic changes, as JSON only: "
    '{{"chapters": [{{"time": "mm:ss", "title": "..."}}]}}. Use only time markers present in the text. '
    "Titles are short (2 to 7 words), in {language}."
)
_TIME = re.compile(r"^(?:(\d{1,2}):)?(\d{1,3}):(\d{2})$")


def parse_time(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value) if value >= 0 else None
    m = _TIME.match(str(value).strip().strip("[]"))
    if not m:
        return None
    return (int(m.group(1)) * 3600 if m.group(1) else 0) + int(m.group(2)) * 60 + int(m.group(3))


def parse_reply(raw: str) -> list[tuple[float, str]]:
    """Extract (start, title) pairs from a model reply; tolerant of fences and prose, strict about shape."""
    m = re.search(r"\{.*\}|\[.*\]", raw, re.S)
    if not m:
        raise LlmError("llm_bad_response", "The model reply contained no JSON")
    try:
        data = json.loads(m.group(0))
    except ValueError as e:
        raise LlmError("llm_bad_response", "The model reply was not valid JSON") from e
    items = data.get("chapters") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise LlmError("llm_bad_response", "The model reply had the wrong shape")
    out: list[tuple[float, str]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        t = parse_time(it.get("time", it.get("start")))
        title = " ".join(str(it.get("title", "")).split())[:120]
        if t is not None and title:
            out.append((t, title))
    return out


def normalize(items: list[tuple[float, str]], duration: float) -> list[tuple[float, str]]:
    """Sorted, inside the video, no near-duplicates, capped; the first chapter always starts at 0."""
    clean: list[tuple[float, str]] = []
    for t, title in sorted(items, key=lambda x: x[0]):
        if duration and t > duration:
            continue
        if clean and t - clean[-1][0] < MIN_GAP:
            continue
        clean.append((t, title))
    if clean and clean[0][0] > 0:
        clean[0] = (0.0, clean[0][1])
    return clean[:MAX_CHAPTERS]


class ChapterService:
    def __init__(self, db: Database, lib: Library, queue: JobQueue, llms: LlmFactory) -> None:
        self.db, self.lib, self.queue, self.llms = db, lib, queue, llms
        queue.handlers["chapters"] = self.run

    def get(self, video_id: int) -> dict[str, Any]:
        self.lib.raw_video(video_id)
        with self.db.connect() as c:
            rows = c.execute("SELECT start, title, source FROM chapters WHERE video_id=? ORDER BY idx", (video_id,)).fetchall()
        return {"source": rows[0]["source"] if rows else None, "chapters": [{"start": r["start"], "title": r["title"]} for r in rows]}

    def save(self, video_id: int, items: list[tuple[float, str]], source: str, *, only_if_empty_or_llm: bool = False) -> int:
        """Replace the chapters atomically. YouTube's own chapters are never overwritten by generated ones."""
        items = normalize(items, 0)
        with self.db.tx() as c:
            if c.execute("SELECT 1 FROM videos WHERE id=?", (video_id,)).fetchone() is None:
                raise NotFound("Video not found")
            if only_if_empty_or_llm and c.execute("SELECT 1 FROM chapters WHERE video_id=? AND source='youtube'", (video_id,)).fetchone():
                return 0
            c.execute("DELETE FROM chapters WHERE video_id=?", (video_id,))
            c.executemany("INSERT INTO chapters(video_id,idx,start,title,source) VALUES(?,?,?,?,?)",
                          [(video_id, i, t, title, source) for i, (t, title) in enumerate(items)])
        return len(items)

    def save_youtube(self, video_id: int, items: list[tuple[float, str]]) -> None:
        """Called after a probe: store YouTube's chapters when it has any (never wipes existing ones when it has none)."""
        if items:
            self.save(video_id, items, "youtube")

    def delete(self, video_id: int) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM chapters WHERE video_id=?", (video_id,))

    def submit(self, video_id: int, lang: str, provider: str | None = None, force: bool = False) -> dict[str, Any]:
        if lang not in LANGS:
            raise Invalid("Unsupported language")
        v = self.lib.raw_video(video_id)
        load_transcript(self.lib, video_id)
        self.llms.ensure_ready("chapters", provider)
        job, _ = self.queue.enqueue("chapters", f"chapters:{video_id}", {"video_id": video_id, "lang": lang, "provider": provider, "force": force}, v["title"])
        return job

    def run(self, ctx: JobContext) -> None:
        p = ctx.payload
        vid, lang = p["video_id"], p.get("lang") or "en"
        v = self.lib.raw_video(vid)
        if self.get(vid)["source"] == "youtube" and not p.get("force"):
            return  # YouTube's own chapters are authoritative
        _, cues = load_transcript(self.lib, vid)
        llm = self.llms.for_task("chapters", p.get("provider"))
        chunks = chunk_transcript(cues, chunk_budget(llm.provider, self.lib.settings.get().ollama_num_ctx))
        found: list[tuple[float, str]] = []
        for i, ch in enumerate(chunks):
            if ctx.cancel.is_set():
                raise Cancelled()
            ctx.progress(i / max(len(chunks), 1), f"{i + 1}/{len(chunks)}")
            minutes = max((ch.end - ch.start) / 60, 1)
            n = "2 to 4" if minutes > 8 else "1 to 2"
            raw = llm.complete(SYSTEM.format(n=n, language=OUT_NAME[lang]), ch.text, json_mode=True, max_tokens=600, cancel=ctx.cancel)
            found += [(t, title) for t, title in parse_reply(raw) if ch.start - 1 <= t <= ch.end + 5]
        items = normalize(found, float(v["duration"] or 0))
        if len(items) < 2:
            raise LlmError("llm_bad_response", "The model found no usable chapters")
        self.save(vid, items, "llm", only_if_empty_or_llm=not p.get("force"))
        ctx.progress(1.0, "done")
