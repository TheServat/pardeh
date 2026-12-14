"""Per-video translation glossary: terms, names and recurring phrases with one chosen Persian rendering (or "keep English").

One cheap LLM call reads the whole transcript. The result is cached per transcript hash in the database, shown to the
user and editable. A user-edited glossary is never overwritten by a later extraction.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass

from ..adapters.db import Database
from ..adapters.translators import TranslationError, _LlmTranslator

MAX_TERMS = 60
MAX_TRANSCRIPT_CHARS = 120_000  # ~30k tokens: enough for several hours of speech; the rest adds terms, not cost-worthy signal
_FENCE = re.compile(r"\{.*\}|\[.*\]", re.S)


@dataclass(frozen=True)
class Term:
    en: str
    fa: str = ""       # chosen Persian rendering; empty with keep=True
    keep: bool = False  # leave the English term as it is inside the Persian sentence

    def clean(self) -> "Term | None":
        en, fa = " ".join(self.en.split())[:80], " ".join(self.fa.split())[:80]
        if not en or (not fa and not self.keep):
            return None
        return Term(en, "" if self.keep else fa, self.keep)


def clean_terms(raw: list) -> list[Term]:
    """Validate untrusted entries (model output or API body): dict shape, bounded sizes, unique by English term."""
    seen: dict[str, Term] = {}
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("en"), str):
            continue
        t = Term(item["en"], str(item.get("fa") or ""), bool(item.get("keep", False))).clean()
        if t and t.en.casefold() not in seen:
            seen[t.en.casefold()] = t
    return list(seen.values())[:MAX_TERMS]


def transcript_hash(texts: list[str]) -> str:
    h = hashlib.sha256()
    for t in texts:
        h.update(t.encode()); h.update(b"\n")
    return h.hexdigest()[:32]


def glossary_hash(terms: list[Term]) -> str:
    """Stable id of the glossary content: part of the translation cache key so an edit re-translates affected text."""
    return hashlib.sha256(json.dumps([asdict(t) for t in terms], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12] if terms else "none"


def render(terms: list[Term]) -> str:
    """The glossary block of the system prompt (stable per video, so it stays inside the cached prefix)."""
    if not terms:
        return ""
    lines = [f"- {t.en} => {'(keep in English)' if t.keep else t.fa}" for t in terms]
    return "Glossary (use these renderings consistently, in every sentence):\n" + "\n".join(lines)


EXTRACT_SYSTEM = (
    "You prepare a translation glossary for English video subtitles that will be translated into Persian. Read the whole transcript and "
    f"list at most {MAX_TERMS} technical terms, product or person names and recurring phrases whose translation must stay consistent. "
    'For each give a natural Persian rendering in "fa", or set "keep": true (and an empty "fa") when the term is normally left in English '
    '(names, code, brands, acronyms). Skip common words. Reply ONLY with JSON: {"terms": [{"en": "...", "fa": "...", "keep": false}]}.'
)


def parse_terms(raw: str) -> list[Term]:
    m = _FENCE.search(raw.strip())
    if not m:
        raise TranslationError("Glossary reply contained no JSON")
    try:
        data = json.loads(m.group(0))
    except ValueError as e:
        raise TranslationError("Glossary reply was not valid JSON") from e
    return clean_terms(data.get("terms") if isinstance(data, dict) else data)


def extract(llm: _LlmTranslator, texts: list[str]) -> list[Term]:
    body = "\n".join(texts)[:MAX_TRANSCRIPT_CHARS]
    return parse_terms(llm.complete_json(EXTRACT_SYSTEM, "Transcript:\n" + body, MAX_TERMS * 20))


class GlossaryStore:
    """One row per video: terms + the transcript hash they were made for + whether the user edited them."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, video_id: int) -> dict | None:
        with self.db.connect() as c:
            r = c.execute("SELECT transcript_hash, terms, edited FROM glossaries WHERE video_id=?", (video_id,)).fetchone()
        if r is None:
            return None
        return {"transcript_hash": r["transcript_hash"], "terms": [asdict(t) for t in clean_terms(json.loads(r["terms"]))], "edited": bool(r["edited"])}

    def terms(self, video_id: int) -> list[Term]:
        g = self.get(video_id)
        return clean_terms(g["terms"]) if g else []

    def reusable(self, video_id: int, thash: str) -> list[Term] | None:
        """This video's glossary when it is the user's or still matches the transcript, else a same-transcript one from another video."""
        with self.db.connect() as c:
            own = c.execute("SELECT transcript_hash, terms, edited FROM glossaries WHERE video_id=?", (video_id,)).fetchone()
            if own and (own["edited"] or own["transcript_hash"] == thash):
                return clean_terms(json.loads(own["terms"]))
            other = c.execute("SELECT terms FROM glossaries WHERE transcript_hash=? AND edited=0 LIMIT 1", (thash,)).fetchone()
        return clean_terms(json.loads(other["terms"])) if other else None

    def save_extracted(self, video_id: int, thash: str, terms: list[Term]) -> None:
        """Atomic upsert that never overwrites a user's edit (also when an edit lands while extraction runs)."""
        with self.db.tx() as c:
            c.execute("INSERT INTO glossaries(video_id, transcript_hash, terms, edited) VALUES(?,?,?,0) "
                      "ON CONFLICT(video_id) DO UPDATE SET transcript_hash=excluded.transcript_hash, terms=excluded.terms WHERE edited=0",
                      (video_id, thash, json.dumps([asdict(t) for t in terms], ensure_ascii=False)))

    def save_edited(self, video_id: int, terms: list[Term]) -> None:
        with self.db.tx() as c:
            c.execute("INSERT INTO glossaries(video_id, transcript_hash, terms, edited) VALUES(?,?,?,1) "
                      "ON CONFLICT(video_id) DO UPDATE SET terms=excluded.terms, edited=1",
                      (video_id, "", json.dumps([asdict(t) for t in terms], ensure_ascii=False)))

    def reset(self, video_id: int) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM glossaries WHERE video_id=?", (video_id,))
