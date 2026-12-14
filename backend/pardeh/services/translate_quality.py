"""Quality checks for subtitle translations: per-item validation, draft flagging and reading speed."""
from __future__ import annotations

import re

from ..domain.subtitles import Cue
from .glossary import Term

MAX_CPS = 17.0  # characters per second a viewer can comfortably read
_FA_LETTER = re.compile(r"[ء-يٰ-ۓە]")
_LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]{2,}")
_LATIN_LETTER = re.compile(r"[A-Za-z]")
_CODE = re.compile(r"`[^`]*`|https?://\S+|[\w.+-]+@\S+")


def persian_ratio(text: str) -> float:
    """Share of Persian letters among all letters, ignoring code/URLs."""
    t = _CODE.sub(" ", text)
    fa = len(_FA_LETTER.findall(t))
    en = len(_LATIN_LETTER.findall(t))
    return fa / (fa + en) if fa + en else 1.0


def _keep_terms(glossary: list[Term]) -> set[str]:
    return {w.casefold() for t in glossary if t.keep for w in re.findall(r"[A-Za-z][A-Za-z'’-]*", t.en)}


def _stray_english(fa: str, glossary: list[Term]) -> list[str]:
    keep = _keep_terms(glossary)
    return [w for w in _LATIN_WORD.findall(_CODE.sub(" ", fa)) if w.casefold() not in keep]


def _fold(s: str) -> str:
    return re.sub(r"[\s\u200c]+", "", s.casefold())


def _all_keep(src: str, glossary: list[Term]) -> bool:
    """The source's English words are all glossary keep-English terms (so an unchanged line is correct)."""
    keep = _keep_terms(glossary)
    return bool(keep) and {w.casefold() for w in _LATIN_WORD.findall(src)} <= keep


def _missing_terms(src: str, fa: str, glossary: list[Term]) -> bool:
    low, folded = src.casefold(), _fold(fa)
    return any(t.en.casefold() in low and _fold(t.en if t.keep else t.fa) not in folded for t in glossary)


def validate(src: str, fa: str, glossary: list[Term] | None = None) -> str | None:
    """None when the translation is acceptable, else a short reason: empty | script | ratio | identical."""
    glossary = glossary or []
    fa, src = fa.strip(), src.strip()
    if not fa:
        return "empty"
    src_letters = len(_LATIN_LETTER.findall(_CODE.sub(" ", src)))
    keep_only = _all_keep(src, glossary)
    if src_letters >= 3 and persian_ratio(fa) < 0.5 and not keep_only:
        return "script"
    if len(src) >= 12 and not 0.25 <= len(fa) / len(src) <= 3.0:
        return "ratio"
    if src_letters >= 3 and _fold(fa) == _fold(src) and not keep_only:
        return "identical"
    return None


def flag_draft(src: str, fa: str, glossary: list[Term] | None = None) -> str | None:
    """Heuristic check of a machine draft (Google): why an LLM should look at it, or None. Costs nothing."""
    glossary = glossary or []
    reason = validate(src, fa, glossary)
    if reason:
        return reason
    if len(_stray_english(fa, glossary)) >= 2:
        return "english_left"
    if len(src) >= 20 and not 0.4 <= len(fa) / len(src) <= 2.0:
        return "ratio"
    if _missing_terms(src, fa, glossary):
        return "glossary"
    return None


def cps(cue: Cue) -> float:
    return len(cue.text.replace("\n", "")) / max(cue.end - cue.start, 0.2)


def too_fast(cues: list[Cue], limit: float = MAX_CPS) -> list[int]:
    return [i for i, c in enumerate(cues) if c.text.strip() and c.text != "…" and cps(c) > limit]


def glossary_violations(src_texts: list[str], fa_texts: list[str], glossary: list[Term]) -> int:
    """How many (sentence, term) pairs have the term in the source but not its chosen rendering (evaluation metric)."""
    return sum(1 for s, f in zip(src_texts, fa_texts) for t in glossary
               if t.en.casefold() in s.casefold() and _fold(t.en if t.keep else t.fa) not in _fold(f))
