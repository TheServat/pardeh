"""Pure subtitle logic: cues, WebVTT/SRT parsing and writing, cleaning, segmentation."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})")
_ARROW = re.compile(r"^\s*(\S+)\s+-->\s+(\S+)")
_TAG = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def parse_timestamp(value: str) -> float:
    m = _TS.fullmatch(value.strip())
    if not m:
        raise ValueError(f"bad timestamp: {value!r}")
    h, mi, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000


def format_timestamp(seconds: float, sep: str = ".") -> str:
    ms_total = max(0, round(seconds * 1000))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def parse_cues(content: str) -> list[Cue]:
    """Parse WebVTT or SRT text into cues. Tolerant: skips malformed blocks."""
    content = content.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", content):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            m = _ARROW.match(line)
            if not m:
                continue
            try:
                start, end = parse_timestamp(m.group(1)), parse_timestamp(m.group(2))
            except ValueError:
                break
            text = "\n".join(t for t in lines[i + 1 :] if t.strip())
            if text and end > start:
                cues.append(Cue(start, end, text))
            break
    return cues


def to_vtt(cues: list[Cue]) -> str:
    out = ["WEBVTT", ""]
    for c in cues:
        out += [f"{format_timestamp(c.start)} --> {format_timestamp(c.end)}", c.text, ""]
    return "\n".join(out)


def to_srt(cues: list[Cue]) -> str:
    out: list[str] = []
    for i, c in enumerate(cues, 1):
        out += [str(i), f"{format_timestamp(c.start, ',')} --> {format_timestamp(c.end, ',')}", c.text, ""]
    return "\n".join(out)


def clean_auto_captions(cues: list[Cue]) -> list[Cue]:
    """Undo YouTube's rolling auto-caption format: strip inline tags, drop repeated lines."""
    result: list[Cue] = []
    prev_lines: set[str] = set()
    for cue in cues:
        lines = [_TAG.sub("", ln).strip() for ln in cue.text.split("\n")]
        lines = [ln for ln in lines if ln]
        fresh = [ln for ln in lines if ln not in prev_lines]
        prev_lines = set(lines)
        if not fresh or cue.end - cue.start < 0.15:
            continue
        text = " ".join(fresh)
        if result and result[-1].text == text:
            result[-1] = replace(result[-1], end=max(result[-1].end, cue.end))
            continue
        result.append(Cue(cue.start, cue.end, text))
    # Make sure cues do not overlap the following one.
    for i in range(len(result) - 1):
        if result[i].end > result[i + 1].start:
            result[i] = replace(result[i], end=result[i + 1].start)
    return merge_short_cues([c for c in result if c.end > c.start])


def merge_short_cues(cues: list[Cue], max_chars: int = 84, max_line: int = 42, max_duration: float = 7.0, max_gap: float = 0.35) -> list[Cue]:
    """Merge consecutive fragments into readable cues of at most two lines."""
    out: list[Cue] = []
    for c in cues:
        if out:
            p = out[-1]
            joined = p.text.replace("\n", " ") + " " + c.text
            if (c.start - p.end <= max_gap and len(joined) <= max_chars and c.end - p.start <= max_duration
                    and not re.search(r"[.!?؟…]$", p.text)):
                out[-1] = Cue(p.start, c.end, _wrap(joined, max_line, 2))
                continue
        out.append(c)
    return out


def plan_subtitles(manual: list[str], auto: list[str], wanted: list[str]) -> list[tuple[str, str]]:
    """Decide which YouTube tracks to fetch: returns (youtube_lang, our_track) pairs.

    English: manual `en`, else the original-language auto track `en-orig`, else auto `en` when the
    video is spoken in English (no other `-orig` track exists, so `en` is not a machine translation).
    Persian: manual `fa` as `fa`; otherwise YouTube's machine translation is stored as the separate
    `fa-yt` track so our own translation (`fa`) stays the preferred one.
    """
    plan: list[tuple[str, str]] = []
    if "en" in wanted:
        others = [l for l in auto if l.endswith("-orig") and l != "en-orig"]
        if "en" in manual:
            plan.append(("en", "en"))
        elif "en-orig" in auto:
            plan.append(("en-orig", "en"))
        elif "en" in auto and not others:
            plan.append(("en", "en"))
    if "fa" in wanted:
        if "fa" in manual:
            plan.append(("fa", "fa"))
        elif "fa" in auto:
            plan.append(("fa", "fa-yt"))
    return plan


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str


def segment_words(
    words: list[Word],
    max_chars: int = 42,
    max_lines: int = 2,
    max_duration: float = 6.0,
    max_gap: float = 0.8,
) -> list[Cue]:
    """Group word timestamps into readable cues (sentence ends, long gaps, size limits)."""
    cues: list[Cue] = []
    buf: list[Word] = []

    def length(ws: list[Word]) -> int:
        return len(" ".join(w.text.strip() for w in ws))

    def flush() -> None:
        nonlocal buf
        if buf:
            cues.append(Cue(buf[0].start, buf[-1].end, _wrap(" ".join(w.text.strip() for w in buf), max_chars, max_lines)))
            buf = []

    for w in words:
        if not w.text.strip():
            continue
        if buf and (
            w.start - buf[-1].end > max_gap
            or length(buf + [w]) > max_chars * max_lines
            or w.end - buf[0].start > max_duration
        ):
            flush()
        buf.append(w)
        if re.search(r"[.!?؟…]$", w.text.strip()) and length(buf) > max_chars // 2:
            flush()
    flush()
    return cues


def _wrap(text: str, max_chars: int, max_lines: int) -> str:
    if len(text) <= max_chars or max_lines < 2:
        return text
    mid = len(text) // 2
    left = text.rfind(" ", 0, mid + 1)
    right = text.find(" ", mid)
    cut = min((c for c in (left, right) if c > 0), key=lambda c: abs(c - mid), default=-1)
    return text if cut < 0 else text[:cut] + "\n" + text[cut + 1 :]
