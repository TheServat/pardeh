"""The translation modes behind one entry point: google | google+llm-fix | llm | local.

Every mode ends in the same Persian normaliser, so the output is typographically consistent whatever the provider.
Usage and cost are tracked per job and stored with the subtitle track (translation_info).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..adapters.db import Database
from ..adapters.translators import Translator, Usage, _LlmTranslator
from ..domain.errors import Cancelled
from ..domain.persian import normalize
from ..domain.subtitles import Cue
from .glossary import GlossaryStore, Term, extract, glossary_hash, transcript_hash
from .model_catalog import static_price
from .sentences import TranslationCache, apply_sentences, sentence_texts, translate_texts
from .settings import Settings
from .translate_llm import fix_flagged, shorten_cues, translate_sentences
from .translation import translate_cues

log = logging.getLogger("pardeh.translate")
Progress = Callable[[float, str], None]
PROMPT_VERSION = "v1"  # bump when the style prompt changes in a way that should invalidate cached LLM sentences


def estimate_cost_usd(usage: Usage, model: str) -> float | None:
    """The provider-reported cost, else tokens x the built-in price (an upper bound: cached input is cheaper). None if unknown."""
    if usage.cost_usd is not None:
        return round(usage.cost_usd, 6)
    price = static_price(model)
    if price is None:
        return None
    return round(usage.input_tokens / 1e6 * price[0] + usage.output_tokens / 1e6 * price[1], 6)


class InfoStore:
    """How each translated track was produced (mode, model, tokens, cost, sentences that fell back to Google)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save(self, video_id: int, lang: str, info: dict) -> None:
        with self.db.tx() as c:
            c.execute("INSERT INTO translation_info(video_id, lang, info) VALUES(?,?,?) "
                      "ON CONFLICT(video_id, lang) DO UPDATE SET info=excluded.info", (video_id, lang, json.dumps(info, ensure_ascii=False)))

    def get(self, video_id: int, lang: str) -> dict | None:
        with self.db.connect() as c:
            r = c.execute("SELECT info FROM translation_info WHERE video_id=? AND lang=?", (video_id, lang)).fetchone()
        return json.loads(r["info"]) if r else None


@dataclass
class Env:
    """Everything a run needs; built per job by the pipeline (so tests inject fakes)."""
    settings: Settings
    cache: TranslationCache
    glossaries: GlossaryStore
    google: object                       # TextTranslator
    llm: _LlmTranslator | None           # the "llm" mode model (translate task); None = no LLM configured
    fixer: _LlmTranslator | None         # the "google+llm-fix" model (polish task)
    local: Translator | None            # Ollama translator for "local"
    video_id: int
    progress: Progress
    cancel: threading.Event
    checkpoint: Path | None = None
    sleep: Callable[[float], None] = time.sleep
    src: str = "en"
    dst: str = "fa"


@dataclass
class Result:
    cues: list[Cue]
    info: dict = field(default_factory=dict)

    def summary(self) -> str:
        i = self.info
        parts = [f"{i.get('mode')}"]
        if i.get("input_tokens") or i.get("output_tokens"):
            parts.append(f"{(i.get('input_tokens', 0) + i.get('output_tokens', 0)) / 1000:.1f}k tokens")
        if i.get("cost_usd") is not None:
            parts.append(f"${i['cost_usd']:.4f}")
        if i.get("fallback_sentences"):
            parts.append(f"{len(i['fallback_sentences'])} via Google")
        return " · ".join(parts)


def _span(progress: Progress, lo: float, hi: float) -> Progress:
    return lambda f, m: progress(lo + (hi - lo) * f, m)


def _finish(cues: list[Cue], digits: str) -> list[Cue]:
    return [Cue(c.start, c.end, normalize(c.text, digits)) for c in cues]  # type: ignore[arg-type]


def _usage_info(info: dict, *llms: _LlmTranslator | None) -> None:
    total = Usage()
    cost: float | None = None
    for llm in llms:
        if llm is None:
            continue
        total.merge(llm.usage)
        c = estimate_cost_usd(llm.usage, llm.model)
        if c is not None:
            cost = (cost or 0.0) + c
    info.update(calls=total.calls, input_tokens=total.input_tokens, output_tokens=total.output_tokens, cached_tokens=total.cached_tokens,
                cost_usd=round(cost, 6) if cost is not None else None)


def _cost_note(llm: _LlmTranslator) -> Callable[[], str]:
    def note() -> str:
        c = estimate_cost_usd(llm.usage, llm.model)
        return f" · ${c:.4f}" if c is not None else ""
    return note


def run(mode: str, cues: list[Cue], env: Env) -> Result:
    s = env.settings
    if mode == "llm" and env.llm is None:
        mode = "google+llm-fix" if env.fixer else "google"  # no LLM configured: degrade instead of failing
    if mode == "google+llm-fix" and env.fixer is None:
        mode = "google"
    if mode == "local" and env.local is None:
        mode = "google"
    digits = s.persian_digits
    info: dict = {"mode": mode, "src": env.src, "dst": env.dst, "at": int(time.time())}
    groups, texts = sentence_texts(cues)
    if not texts:
        return Result(list(cues), info)

    if mode == "local":
        assert env.local is not None and env.checkpoint is not None
        out = translate_cues(cues, env.local, env.src, env.dst, s.translate_batch_size, env.checkpoint, env.progress, env.cancel)
        _usage_info(info, env.local if isinstance(env.local, _LlmTranslator) else None)
        return Result(_finish(out, digits), info)

    if mode == "google":
        done = translate_texts(texts, env.google, env.cache, "google", env.src, env.dst, env.progress, env.cancel)  # type: ignore[arg-type]
        return Result(_finish(apply_sentences(cues, groups, {i: normalize(v, digits) for i, v in done.items()}), digits), info)

    if mode == "google+llm-fix":
        assert env.fixer is not None
        drafts = translate_texts(texts, env.google, env.cache, "google", env.src, env.dst, _span(env.progress, 0, 0.7), env.cancel)  # type: ignore[arg-type]
        drafts = {i: normalize(v, digits) for i, v in drafts.items()}
        terms = env.glossaries.terms(env.video_id) if s.translate_glossary else []  # an existing glossary only: no extra call
        fixed, kept = fix_flagged(texts, drafts, env.fixer, terms, _span(env.progress, 0.7, 0.95), env.cancel, s.translate_sentence_batch, env.sleep)
        final = {**drafts, **{i: normalize(v, digits) for i, v in fixed.items()}}
        out = _finish(apply_sentences(cues, groups, final), digits)
        info.update(model=env.fixer.model, sentences=len(texts), fixed=len(fixed), fix_failed=len(kept), glossary_terms=len(terms))
        out = _shorten(out, env, info, env.fixer)
        _usage_info(info, env.fixer)
        return Result(out, info)

    # llm
    llm = env.llm
    assert llm is not None
    terms = _glossary(texts, llm, env, _span(env.progress, 0, 0.05)) if s.translate_glossary else []
    provider_key = f"llm:{llm.model}:{glossary_hash(terms)}:{PROMPT_VERSION}"  # an edited glossary or model never reuses old sentences
    outcome = translate_sentences(texts, llm, terms, env.cache, provider_key, env.google, _span(env.progress, 0.05, 0.9), env.cancel,  # type: ignore[arg-type]
                                  s.translate_sentence_batch, env.src, env.dst, env.sleep, _cost_note(llm))
    final = {i: normalize(v, digits) for i, v in outcome.texts.items()}
    out = _finish(apply_sentences(cues, groups, final), digits)
    info.update(model=llm.model, sentences=len(texts), glossary_terms=len(terms), fallback_sentences=sorted(outcome.fallback),
                llm_unavailable=outcome.llm_unavailable)
    out = _shorten(out, env, info, llm)
    _usage_info(info, llm)
    return Result(out, info)


def _glossary(texts: list[str], llm: _LlmTranslator, env: Env, progress: Progress) -> list[Term]:
    """Reuse the stored glossary (user's or same transcript) or extract one; extraction failure only means no glossary."""
    thash = transcript_hash(texts)
    terms = env.glossaries.reusable(env.video_id, thash)
    if terms is not None:
        return terms
    progress(0.0, "glossary")
    try:
        terms = extract(llm, texts)
    except Exception as e:  # the glossary is an improvement, never a reason to fail the translation
        log.warning("glossary skipped: %s", e)
        return []
    env.glossaries.save_extracted(env.video_id, thash, terms)
    return env.glossaries.terms(env.video_id)  # re-read: a user edit that landed meanwhile wins


def _shorten(out: list[Cue], env: Env, info: dict, llm: _LlmTranslator) -> list[Cue]:
    if not env.settings.shorten_long_cues:
        return out
    env.progress(0.95, "shortening")
    try:
        out, n = shorten_cues(out, llm, env.cancel, env.settings.max_cps, env.settings.translate_sentence_batch, env.sleep)
    except Cancelled:
        raise
    except Exception as e:  # shortening is an improvement: keep the long cues on any failure
        log.warning("shortening skipped: %s", e)
        return out
    info["shortened_cues"] = n
    return _finish(out, env.settings.persian_digits)
