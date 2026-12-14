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
    return (int(h or 0) * 3_600_000 + int(mi) * 60_000 + int(s) * 1000 + int(ms)) / 1000  # exact to the ms


def format_timestamp(seconds: float, sep: str = ".") -> str:
    ms_total = max(0, round(seconds * 1000))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _blocks(content: str) -> list[tuple[float, float, list[str]]]:
    """(start, end, text lines) per cue. Blank-looking lines inside a cue (YouTube writes " ") are kept as
    separators only; a block without a timing line continues the previous cue instead of being lost."""
    content = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    out: list[tuple[float, float, list[str]]] = []
    for block in re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", content):
        lines = block.split("\n")
        i = next((n for n, ln in enumerate(lines) if _ARROW.match(ln)), -1)
        if i < 0:
            if out and lines and not re.match(r"^(NOTE|STYLE|REGION)\b", lines[0].strip()):
                out[-1][2].extend(ln for ln in lines if ln.strip())
            continue
        m = _ARROW.match(lines[i])
        try:
            start, end = parse_timestamp(m.group(1)), parse_timestamp(m.group(2))
        except ValueError:
            continue
        out.append((start, end, [ln for ln in lines[i + 1 :] if ln.strip()]))
    return out


def parse_cues(content: str) -> list[Cue]:
    """Parse WebVTT or SRT text into cues. Tolerant: skips malformed blocks."""
    return [Cue(a, b, "\n".join(body)) for a, b, body in _blocks(content) if body and b > a]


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

    def emit(ws: list[Word]) -> None:
        cues.append(Cue(ws[0].start, ws[-1].end, _wrap(" ".join(w.text.strip() for w in ws), max_chars, max_lines)))

    def flush() -> None:
        nonlocal buf
        if buf:
            emit(buf)
            buf = []

    def split_forced() -> None:
        """A limit forces a cut: prefer the last clause break (comma, colon...) in the later part of the buffer."""
        nonlocal buf
        k = max((i for i, w in enumerate(buf) if _CLAUSE.search(w.text.strip())), default=-1)
        if k >= len(buf) // 3 and k < len(buf) - 1:
            emit(buf[: k + 1])
            buf = buf[k + 1 :]
        else:
            flush()

    for w in words:
        if not w.text.strip():
            continue
        if buf and w.start - buf[-1].end > max_gap:
            flush()
        elif buf and _SENTENCE_END.search(w.text.strip()) and length(buf + [w]) <= max_chars * max_lines + 14 \
                and w.end - buf[0].start <= max_duration + 1.5:
            pass  # closes the sentence: keep it with its words
        elif buf and (length(buf + [w]) > max_chars * max_lines or w.end - buf[0].start > max_duration):
            split_forced()
            if buf and (length(buf + [w]) > max_chars * max_lines or w.end - buf[0].start > max_duration):
                flush()
        buf.append(w)
        if _SENTENCE_END.search(w.text.strip()) and length(buf) > max_chars // 3:
            flush()
    flush()
    return cues


_SENTENCE_END = re.compile(r"[.!?؟…][\"')\]]*$")
_CLAUSE = re.compile(r"[,;:،؛]$")
_WORD_TS = re.compile(r"<(\d+:\d{2}:\d{2}\.\d{3})>")
_NON_SPEECH = re.compile(r"^\[[^\]]*\]$")


def parse_timed_words(content: str) -> list[Word]:
    """Word timestamps from YouTube's rolling auto-captions (`word<00:00:01.200><c> next</c>`).

    Each rolling cue repeats the previous line and adds one new line; only the new (last) line carries the
    word times. A word lasts until the next word starts (or its cue ends). Non-speech tags such as `[music]`
    are dropped. Returns [] when the file has no word timing, so callers fall back to line cues.
    """
    if not _WORD_TS.search(content):
        return []
    words: list[Word] = []
    last_line = ""
    for start, end, body in _blocks(content):
        if not body or end - start < 0.05:
            continue
        raw = body[-1]
        plain = " ".join(_TAG.sub("", raw).split())
        if not plain or plain == last_line:
            continue
        last_line = plain
        # Split the line into (start time, text) pieces: the text before the first tag starts with the cue.
        pieces: list[tuple[float, str]] = []
        pos, t = 0, start
        for tm in _WORD_TS.finditer(raw):
            pieces.append((t, raw[pos : tm.start()]))
            t, pos = max(parse_timestamp(tm.group(1)), t), tm.end()
        pieces.append((t, raw[pos:]))
        line_words = [(ts, w) for ts, text in pieces for w in _TAG.sub("", text).split()]
        for n, (ts, w) in enumerate(line_words):
            nxt = line_words[n + 1][0] if n + 1 < len(line_words) else end
            if not _NON_SPEECH.match(w):
                words.append(Word(ts, max(nxt, ts + 0.01), w))
    return words


def pad_cues(cues: list[Cue], min_duration: float = 1.0, tail: float = 0.4, gap: float = 0.04) -> list[Cue]:
    """Give each cue a short reading tail (and a minimum duration) without ever overlapping the next one."""
    out: list[Cue] = []
    for i, c in enumerate(cues):
        limit = cues[i + 1].start - gap if i + 1 < len(cues) else c.end + tail
        end = max(c.end, min(max(c.end + tail, c.start + min_duration), limit))
        out.append(replace(c, end=end))
    return out


def auto_captions_to_cues(content: str) -> list[Cue]:
    """Readable, sentence-aligned cues from a YouTube auto-caption file (word timing when available)."""
    words = parse_timed_words(content)
    if words:
        return pad_cues(segment_words(words))
    return clean_auto_captions(parse_cues(content))


def _wrap(text: str, max_chars: int, max_lines: int) -> str:
    if len(text) <= max_chars or max_lines < 2:
        return text
    mid = len(text) // 2
    left = text.rfind(" ", 0, mid + 1)
    right = text.find(" ", mid)
    cut = min((c for c in (left, right) if c > 0), key=lambda c: abs(c - mid), default=-1)
    return text if cut < 0 else text[:cut] + "\n" + text[cut + 1 :]


def shift_cues(cues: list[Cue], seconds: float) -> list[Cue]:
    """Move every cue by `seconds` (the per-video sync offset). Times are clamped at 0 and cues that end
    up entirely before the start are dropped, so exported files stay valid."""
    if not seconds:
        return list(cues)
    out = []
    for c in cues:
        end = c.end + seconds
        if end > 0:
            out.append(Cue(max(0.0, c.start + seconds), end, c.text))
    return out
