"""Validation of translations written by an agent (pure functions, no I/O).

An agent is a good translator and an unreliable form-filler, so every batch it returns is checked before anything is saved:
the same ids as were handed out (no missing, extra or duplicate cue), sane lengths, no subtitle-format injection, no
bidirectional control characters that could reorder the text on screen, and, for Persian, that the text is really Persian
and not the English echoed back. Problems are reported per cue so the agent can fix just those.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MAX_CUE_CHARS = 400
MAX_LINES = 3
LENGTH_FACTOR = 4.0     # a translation longer than 4x the source (+ slack) is almost certainly a mistake
LENGTH_SLACK = 40
MIN_SCRIPT_RATIO = 0.35  # share of letters that must be Arabic script for a Persian cue (names and terms stay Latin)
MIN_LETTERS = 4         # shorter cues ("OK.", "Yes") are not judged by script
_BIDI_CONTROLS = re.compile("[\u202a-\u202e\u2066-\u2069]")  # embeddings, overrides and isolates: no legitimate use in a subtitle line
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ARABIC = re.compile("[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]")
_LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*")


@dataclass(frozen=True)
class Issue:
    id: int
    code: str
    message: str

    def as_dict(self) -> dict:
        return {"id": self.id, "code": self.code, "message": self.message}


def max_chars_for(source: str) -> int:
    return min(MAX_CUE_CHARS, int(len(source) * LENGTH_FACTOR) + LENGTH_SLACK)


def script_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum(1 for c in letters if _ARABIC.match(c)) / len(letters) if letters else 1.0


def check_cue(cue_id: int, source: str, text: str, dst: str, keep: frozenset[str] = frozenset()) -> list[Issue]:
    out: list[Issue] = []
    t = text.strip()
    if not t:
        return [Issue(cue_id, "empty", "The translation is empty")]
    if _BIDI_CONTROLS.search(t) or _CONTROL.search(t):
        out.append(Issue(cue_id, "control_characters", "Remove control and bidirectional override characters"))
    if "-->" in t:
        out.append(Issue(cue_id, "format_injection", "Subtitle timing markers are not allowed in text"))
    if len(t) > max_chars_for(source):
        out.append(Issue(cue_id, "too_long", f"{len(t)} characters; at most {max_chars_for(source)} for this cue (subtitles must stay short)"))
    if len([ln for ln in t.splitlines() if ln.strip()]) > MAX_LINES:
        out.append(Issue(cue_id, "too_many_lines", f"At most {MAX_LINES} lines"))
    if dst == "fa" and len([c for c in t if c.isalpha()]) >= MIN_LETTERS and script_ratio(t) < MIN_SCRIPT_RATIO:
        src_words = {w.lower() for w in _LATIN_WORD.findall(source)}
        latin = {w.lower() for w in _LATIN_WORD.findall(t)}
        if not latin or not latin <= (src_words | keep):  # only quoting names/terms from the source is fine
            out.append(Issue(cue_id, "not_persian", "The text is not Persian (is it the English source, or another language?)"))
        elif t.casefold() == source.strip().casefold() and len(source) > 12:
            out.append(Issue(cue_id, "untranslated", "The translation is identical to the English source"))
    return out


def check_batch(sources: dict[int, str], items: list[tuple[int, str]], dst: str, keep: frozenset[str] = frozenset()) -> list[Issue]:
    """`sources` maps the batch's cue ids to their source text; `items` is what the agent returned."""
    ids = [i for i, _ in items]
    issues: list[Issue] = []
    seen: set[int] = set()
    for i in ids:
        if i in seen:
            issues.append(Issue(i, "duplicate_id", "Each cue id must appear exactly once"))
        seen.add(i)
    for i in sorted(set(sources) - seen):
        issues.append(Issue(i, "missing", "No translation was given for this cue"))
    for i in sorted(seen - set(sources)):
        issues.append(Issue(i, "unknown_id", "This id is not part of the batch"))
    if issues:
        return issues
    for i, text in items:
        issues += check_cue(i, sources[i], text, dst, keep)
    return issues
