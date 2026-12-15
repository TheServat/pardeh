"""LLM summary article per video: map-reduce over transcript chunks, cached, idempotent, cancellable."""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from ..adapters.db import Database
from ..adapters.llm import LlmClient, LlmError
from ..domain.errors import Cancelled, Invalid, NotFound
from ..domain.subtitles import Cue
from ..domain.transcript import Chunk, chunk_budget, chunk_transcript, clean_article, group_lines, link_stamps, transcript_hash
from .jobs import JobContext, JobQueue
from .library import Library
from .llm_factory import LlmFactory

log = logging.getLogger("pardeh.summaries")
LANGS = ("fa", "en")
LENGTHS = ("short", "detailed")
PROMPT_VERSION = "v1"  # bump to invalidate cached chunk notes when the prompts change
MAX_REDUCE_ROUNDS = 4
TRANSCRIPT_LANGS = ("en", "fa", "fa-yt")  # the English track is the best source; fall back to what exists
OUT_NAME = {"fa": "Persian (Farsi), natural and fluent; keep product names, code and acronyms in English", "en": "English"}

MAP_SYSTEM = (
    "You take notes on one part of a video transcript. Each transcript line starts with a time marker like [03:25]. "
    "Write {detail} in {language}. Start every note with the [mm:ss] marker of the line where the point is made, "
    "copied exactly from the text; never invent a marker. Only state what the text says."
)
FINAL_SYSTEM = (
    "You write a clear Markdown article that summarises a video from timestamped notes. Write in {language}. "
    "Use exactly this structure: a '# ' title; a blockquote line starting with the TL;DR ({tldr}); then {sections} "
    "each introduced by '## ' with a descriptive heading; finally a '## ' section of key takeaways as a bullet list "
    "({takeaways}). Translate the headings into the output language. Cite the moment of each point as [mm:ss] "
    "(or [h:mm:ss]) using only markers present in the notes, placed at the end of the sentence or bullet. "
    "Do not mention the notes, chunks or this instruction. Reply with the Markdown only."
)
DETAIL = {
    "short": {"map": "3 to 6 terse bullet notes", "tldr": "two sentences", "sections": "3 to 4 sections of one short paragraph",
              "takeaways": "4 to 5 bullets", "map_tokens": 500, "final_tokens": 1400},
    "detailed": {"map": "8 to 15 bullet notes with the concrete facts, numbers and names", "tldr": "three or four sentences",
                 "sections": "5 to 8 sections of several paragraphs each", "takeaways": "8 to 10 bullets",
                 "map_tokens": 1100, "final_tokens": 4000},
}


def load_transcript(lib: Library, video_id: int) -> tuple[str, list[Cue]]:
    for lang in TRANSCRIPT_LANGS:
        if lib.subtitle_info(video_id, lang) is not None:
            cues = lib.load_subtitle(video_id, lang)
            if cues:
                return lang, cues
    raise Invalid("no_transcript: this video has no subtitles to work from; generate subtitles first")


def summary_key(video_id: int, lang: str, length: str) -> str:
    return f"summary:{video_id}:{lang}:{length}"  # job dedupe key: one active run per video, language and length


class SummaryService:
    def __init__(self, db: Database, lib: Library, queue: JobQueue, llms: LlmFactory) -> None:
        self.db, self.lib, self.queue, self.llms = db, lib, queue, llms
        queue.handlers["summarize"] = self.run

    # ---- read side ---------------------------------------------------------------
    def get(self, video_id: int, lang: str, length: str) -> dict[str, Any]:
        self._check(lang, length)
        with self.db.connect() as c:
            row = c.execute("SELECT * FROM summaries WHERE video_id=? AND lang=? AND length=?", (video_id, lang, length)).fetchone()
        if row is None:
            raise NotFound("Summary not found")
        out = dict(row)
        try:
            out["stale"] = transcript_hash(load_transcript(self.lib, video_id)[1]) != row["transcript_hash"]
        except Invalid:
            out["stale"] = True
        return out

    def markdown(self, video_id: int, lang: str, length: str) -> tuple[str, str]:
        s = self.get(video_id, lang, length)
        yt = self.lib.raw_video(video_id)["youtube_id"]
        return link_stamps(s["markdown"], yt), f"summary-{video_id}-{lang}-{length}.md"

    def delete(self, video_id: int, lang: str, length: str) -> None:
        self._check(lang, length)
        with self.db.tx() as c:
            c.execute("DELETE FROM summaries WHERE video_id=? AND lang=? AND length=?", (video_id, lang, length))

    # ---- submit ------------------------------------------------------------------
    def submit(self, video_id: int, lang: str, length: str, provider: str | None = None, force: bool = False) -> dict[str, Any]:
        self._check(lang, length)
        v = self.lib.raw_video(video_id)
        _, cues = load_transcript(self.lib, video_id)
        if not force:
            with self.db.connect() as c:
                hit = c.execute("SELECT transcript_hash FROM summaries WHERE video_id=? AND lang=? AND length=?", (video_id, lang, length)).fetchone()
            if hit is not None and hit["transcript_hash"] == transcript_hash(cues):
                return {"cached": True, "job": None}  # same transcript, same options: nothing to recompute
        self.llms.ensure_ready("summary", provider)
        job, _ = self.queue.enqueue("summarize", summary_key(video_id, lang, length),
                                    {"video_id": video_id, "lang": lang, "length": length, "provider": provider, "force": force}, v["title"])
        return {"cached": False, "job": job}

    @staticmethod
    def _check(lang: str, length: str) -> None:
        if lang not in LANGS or length not in LENGTHS:
            raise Invalid("Unsupported summary language or length")

    # ---- job handler -------------------------------------------------------------
    def run(self, ctx: JobContext) -> None:
        p = ctx.payload
        vid, lang, length = p["video_id"], p["lang"], p["length"]
        v = self.lib.raw_video(vid)
        _, cues = load_transcript(self.lib, vid)
        digest = transcript_hash(cues)
        if not p.get("force"):
            with self.db.connect() as c:
                hit = c.execute("SELECT transcript_hash FROM summaries WHERE video_id=? AND lang=? AND length=?", (vid, lang, length)).fetchone()
            if hit is not None and hit["transcript_hash"] == digest:
                return
        llm = self.llms.for_task("summary", p.get("provider"))
        s = self.lib.settings.get()
        chunks = chunk_transcript(cues, chunk_budget(llm.provider, s.ollama_num_ctx))
        detail = DETAIL[length]
        ctx.progress(0.0, "reading")
        notes = self._map(ctx, llm, chunks, lang, length)
        budget = chunk_budget(llm.provider, s.ollama_num_ctx)
        for _ in range(MAX_REDUCE_ROUNDS):  # very long videos: condense the notes until they fit one request
            if len(notes) <= budget:
                break
            system = MAP_SYSTEM.format(detail=detail["map"], language=OUT_NAME[lang])
            notes = "\n".join(self._cached(ctx, llm, system, g, detail["map_tokens"], lang, length) for g in group_lines(notes, budget))
        ctx.progress(0.85, "writing")
        final_system = FINAL_SYSTEM.format(language=OUT_NAME[lang], tldr=detail["tldr"], sections=detail["sections"], takeaways=detail["takeaways"])
        user = f"Video title: {v['title']}\nVideo length: {int(v['duration'] or cues[-1].end)} seconds\n\nNotes:\n{notes}"
        article = llm.complete(final_system, user, max_tokens=detail["final_tokens"], cancel=ctx.cancel)
        if ctx.cancel.is_set():
            raise Cancelled()
        self.store(vid, lang, length, llm.provider, llm.model, article, digest)
        ctx.progress(1.0, "done")

    def store(self, vid: int, lang: str, length: str, provider: str, model: str, article: str, digest: str | None = None) -> str:
        """Validate and save a finished article (from the job above or written by an agent). Returns the stored Markdown."""
        self._check(lang, length)
        v = self.lib.raw_video(vid)
        _, cues = load_transcript(self.lib, vid)
        md = clean_article(article, float(v["duration"] or 0))
        if len(md.strip()) < 40:
            raise LlmError("llm_bad_response", "The article is empty")
        if not md.lstrip().startswith("#"):
            md = f"# {v['title']}\n\n{md}"
        with self.db.tx() as c:  # one transaction; the unique key makes concurrent finishes last-writer-wins, never duplicates
            if c.execute("SELECT 1 FROM videos WHERE id=?", (vid,)).fetchone() is None:
                raise NotFound("Video was deleted")
            c.execute("INSERT INTO summaries(video_id,lang,length,provider,model,transcript_hash,markdown) VALUES(?,?,?,?,?,?,?) "
                      "ON CONFLICT(video_id,lang,length) DO UPDATE SET provider=excluded.provider, model=excluded.model, "
                      "transcript_hash=excluded.transcript_hash, markdown=excluded.markdown, created_at=datetime('now')",
                      (vid, lang, length, provider, model, digest or transcript_hash(cues), md))
        return md

    def _map(self, ctx: JobContext, llm: LlmClient, chunks: list[Chunk], lang: str, length: str) -> str:
        detail = DETAIL[length]
        system = MAP_SYSTEM.format(detail=detail["map"], language=OUT_NAME[lang])
        out: list[str] = []
        for i, ch in enumerate(chunks):
            if ctx.cancel.is_set():
                raise Cancelled()
            ctx.progress(0.8 * i / max(len(chunks), 1), f"{i + 1}/{len(chunks)}")
            out.append(self._cached(ctx, llm, system, ch.text, detail["map_tokens"], lang, length))
        return "\n".join(out)

    def _cached(self, ctx: JobContext, llm: LlmClient, system: str, text: str, max_tokens: int, lang: str, length: str) -> str:
        """Chunk notes are cached by content so a retry or resume after a crash never repeats finished LLM calls."""
        key = "sum:" + hashlib.sha256(f"{PROMPT_VERSION}|{llm.provider}|{llm.model}|{lang}|{length}|{system}|{text}".encode()).hexdigest()
        with self.db.connect() as c:
            row = c.execute("SELECT text FROM tcache WHERE key=?", (key,)).fetchone()
        if row is not None:
            return row["text"]
        out = llm.complete(system, text, max_tokens=max_tokens, cancel=ctx.cancel).strip()
        if not out:
            raise LlmError("llm_bad_response", "The model returned empty notes")
        with self.db.tx() as c:
            c.execute("INSERT OR REPLACE INTO tcache(key,provider,text) VALUES(?,?,?)", (key, llm.provider, out))
        return out
