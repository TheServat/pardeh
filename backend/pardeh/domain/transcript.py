"""Pure helpers for LLM work over transcripts: chunking, timestamps, hashing and article clean-up."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from .subtitles import Cue

# [mm:ss] or [h:mm:ss] (optionally with a range or a trailing arrow glyph) as the model writes citations.
_STAMP = re.compile(r"\[(?:(\d{1,2}):)?(\d{1,3}):(\d{2})\]")
STAMP_EVERY = 25.0  # a time marker is emitted at least this often inside a chunk


def fmt_stamp(seconds: float) -> str:
    s = max(int(seconds), 0)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def parse_stamp(m: re.Match[str]) -> float:
    h, mm, ss = m.group(1), int(m.group(2)), int(m.group(3))
    return (int(h) * 3600 if h else 0) + mm * 60 + ss


def transcript_hash(cues: list[Cue]) -> str:
    """Stable fingerprint of what the model will read (text and timing at 1 s resolution)."""
    h = hashlib.sha256()
    for c in cues:
        h.update(f"{int(c.start)}|{c.text}\n".encode())
    return h.hexdigest()


@dataclass(frozen=True)
class Chunk:
    start: float
    end: float
    text: str  # lines such as "[01:25] some words ..."


def chunk_transcript(cues: list[Cue], max_chars: int) -> list[Chunk]:
    """Split cues into time-ordered chunks of at most ~`max_chars`, each line carrying a time marker."""
    chunks: list[Chunk] = []
    lines: list[str] = []
    size, c_start, c_end, last_mark = 0, 0.0, 0.0, -1e9
    for cue in cues:
        text = " ".join(cue.text.split())
        if not text:
            continue
        if lines and size + len(text) + 10 > max_chars:
            chunks.append(Chunk(c_start, c_end, "\n".join(lines)))
            lines, size, last_mark = [], 0, -1e9
        if not lines:
            c_start = cue.start
        if cue.start - last_mark >= STAMP_EVERY or not lines:
            lines.append(f"[{fmt_stamp(cue.start)}] {text}")
            last_mark = cue.start
            size += len(text) + 10
        else:
            lines[-1] += " " + text
            size += len(text) + 1
        c_end = cue.end
    if lines:
        chunks.append(Chunk(c_start, c_end, "\n".join(lines)))
    return chunks


def chunk_budget(provider: str, num_ctx: int) -> int:
    """Characters of transcript per request. Local models get a budget that fits their (small) context."""
    if provider == "ollama":
        ctx = min(max(num_ctx, 4096), 16384)  # below 4k the prompt does not fit; above 16k a small GPU spills to CPU
        return int((ctx - 1500) * 2.5)  # leave room for the instructions and the answer
    return 24000


def clean_article(markdown: str, duration: float) -> str:
    """Drop citations that point outside the video and normalise whitespace of a model-written article."""
    limit = duration + 5 if duration > 0 else float("inf")

    def fix(m: re.Match[str]) -> str:
        t = parse_stamp(m)
        return f"[{fmt_stamp(t)}]" if t <= limit else ""

    text = _STAMP.sub(fix, markdown.strip())
    text = re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", text)  # models like to fence the whole answer
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text)).strip() + "\n"


def link_stamps(markdown: str, youtube_id: str | None) -> str:
    """Export form: citations become links to the YouTube moment (plain stamps for local files)."""
    if not youtube_id:
        return markdown
    return _STAMP.sub(lambda m: f"[{fmt_stamp(parse_stamp(m))}](https://youtu.be/{youtube_id}?t={int(parse_stamp(m))})", markdown)


def group_lines(text: str, max_chars: int) -> list[str]:
    """Pack lines of already time-marked notes into groups of at most `max_chars` (a long line stays whole)."""
    groups: list[str] = []
    cur: list[str] = []
    size = 0
    for line in (ln for ln in text.split("\n") if ln.strip()):
        if cur and size + len(line) + 1 > max_chars:
            groups.append("\n".join(cur))
            cur, size = [], 0
        cur.append(line)
        size += len(line) + 1
    if cur:
        groups.append("\n".join(cur))
    return groups
