"""Context-aware LLM subtitle translation.

Sentence groups go in large batches with a stable system prefix (style guide + glossary, cache friendly), the previous two
translated sentences as context, and structured JSON output keyed by id so alignment is guaranteed. Every item is validated;
only the failed ids are retried (bounded, with backoff and jitter) and persistent failures fall back to Google and are marked.
Validated results are persisted per batch, so a cancelled or crashed job resumes without paying twice.
"""
from __future__ import annotations

import json
import random
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from ..adapters.translators import TranslationError, _LlmTranslator
from ..domain.errors import Cancelled
from ..domain.subtitles import Cue, _wrap
from .glossary import Term, render
from .sentences import TextTranslator, TranslationCache, _translate_pack, pack
from .translate_quality import MAX_CPS, cps, flag_draft, validate

MAX_ATTEMPTS = 3
CIRCUIT_BREAKER = 2  # consecutive batches whose every call failed: stop paying for a dead provider and use Google
Progress = Callable[[float, str], None]

STYLE = (
    "You are a professional subtitle translator from English to Persian (Farsi). Write natural, fluent, spoken Persian as a native "
    "speaker would say it on screen: no literal word-for-word calques, correct idioms, the speaker's tone kept. Be concise for reading "
    "speed (about 17 characters per second at most): drop fillers and repetitions, never drop meaning. Use the glossary renderings "
    "consistently. Keep names, code, formulas, URLs and numbers in Latin script unchanged. Use Persian punctuation and half spaces "
    "(نیم‌فاصله) in words like می‌کند and کتاب‌ها. Output only the translations: no explanations, no notes. "
    "Never merge or split items: return exactly one translation for every requested id. "
    'Reply ONLY with JSON: {"items": [{"id": 1, "fa": "..."}]}.'
)
FIX_STYLE = (
    "You are a Persian subtitle editor. Each item has the English original and a machine-translated Persian draft that a quality check "
    "flagged (untranslated English, a glossary term translated differently, or a suspicious length). Rewrite the Persian so it is "
    "accurate, natural spoken Persian and concise; keep what is already good. Use the glossary renderings. Keep names, code and "
    'numbers in Latin script. No explanations. Reply ONLY with JSON: {"items": [{"id": 1, "fa": "..."}]} with every requested id once.'
)
SHORTEN_STYLE = (
    "You shorten Persian subtitle lines that are too long to read in time. Each item gives the Persian line and max_chars. Rewrite it "
    "with the same meaning in at most max_chars characters, in natural spoken Persian; drop fillers first. Keep names, code and "
    'numbers. Reply ONLY with JSON: {"items": [{"id": 1, "fa": "..."}]} with every requested id once.'
)


@dataclass
class Outcome:
    """What a pass did: translations by id, which ids fell back to Google, and a note when the LLM was unusable."""
    texts: dict[int, str] = field(default_factory=dict)
    fallback: set[int] = field(default_factory=set)
    llm_unavailable: bool = False


def system_prompt(style: str, glossary: list[Term]) -> str:
    g = render(glossary)
    return f"{style}\n\n{g}" if g else style  # style first, glossary second: both are the stable, cacheable prefix


def parse_items(raw: str) -> dict[int, str]:
    """{id: text} from a model reply; tolerates fences and prose; ignores malformed entries and keeps the first of duplicates."""
    m = re.search(r"\{.*\}|\[.*\]", raw.strip(), re.S)
    if not m:
        raise TranslationError("Model reply contained no JSON")
    try:
        data = json.loads(m.group(0))
    except ValueError as e:
        raise TranslationError("Model reply was not valid JSON") from e
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise TranslationError("Model reply had the wrong shape")
    out: dict[int, str] = {}
    for it in items:
        if isinstance(it, dict) and isinstance(it.get("fa"), str) and isinstance(it.get("id"), (int, str)):
            try:
                out.setdefault(int(it["id"]), it["fa"].strip())
            except ValueError:
                continue
    return out


def _flat(s: str) -> str:
    return s.replace("\n", " ")


def run_items(llm: _LlmTranslator, system: str, ids: list[int], make_user: Callable[[list[int]], str], check: Callable[[int, str], str | None],
              cancel: threading.Event, sleep: Callable[[float], None], expected: Callable[[list[int]], int] = lambda ids: 0,
              attempts: int = MAX_ATTEMPTS) -> tuple[dict[int, str], list[int], bool]:
    """Ask for `ids`, accept the valid ones, ask again only for the rest. Returns (accepted, still failing, last call errored)."""
    done: dict[int, str] = {}
    pending = list(ids)
    errored = False
    for attempt in range(attempts):
        if not pending:
            break
        if cancel.is_set():
            raise Cancelled()
        try:
            got = parse_items(llm.complete_json(system, make_user(pending), expected(pending)))
            errored = False
        except TranslationError:
            got, errored = {}, True
        for i in pending:
            if i in got and check(i, got[i]) is None:
                done[i] = got[i]
        pending = [i for i in pending if i not in done]
        if pending and attempt < attempts - 1:
            sleep(min(2 ** attempt, 8) * 0.5 * random.uniform(0.7, 1.4))
    return done, pending, errored


def translate_sentences(texts: list[str], llm: _LlmTranslator, glossary: list[Term], cache: TranslationCache, provider_key: str,
                        fallback: TextTranslator, progress: Progress, cancel: threading.Event, batch_size: int = 40,
                        src: str = "en", dst: str = "fa", sleep: Callable[[float], None] = time.sleep,
                        note: Callable[[], str] = lambda: "") -> Outcome:
    keys = [cache.key(t, src, dst, provider_key) for t in texts]
    cached = cache.get_many(keys)
    out = Outcome(texts={i: cached[k] for i, k in enumerate(keys) if k in cached})
    todo = [i for i in range(len(texts)) if i not in out.texts]
    system = system_prompt(STYLE, glossary)
    total = len(texts)
    progress(len(out.texts) / max(total, 1), f"sentence {len(out.texts)}/{total}")
    dead = 0
    for lo in range(0, len(todo), batch_size):
        if cancel.is_set():
            raise Cancelled()
        batch = todo[lo:lo + batch_size]
        if dead >= CIRCUIT_BREAKER:
            good, failed = {}, batch
        else:
            first = batch[0]
            prev = [(texts[j], out.texts[j]) for j in (first - 2, first - 1) if j >= 0 and j in out.texts]

            def make_user(ids: list[int], prev=prev) -> str:
                ctx = "".join(f"Previous sentence (context only, do not output):\nEN: {_flat(e)}\nFA: {_flat(f)}\n\n" for e, f in prev)
                return ctx + "Translate these sentences:\n" + "\n".join(f"[{i}] {_flat(texts[i])}" for i in ids)

            good, failed, errored = run_items(llm, system, batch, make_user, lambda i, fa: validate(texts[i], fa, glossary), cancel, sleep,
                                              lambda ids: sum(len(texts[i]) for i in ids) // 2 + 20 * len(ids))
            dead = dead + 1 if errored and not good else 0
        if good:
            cache.put_many({keys[i]: (provider_key, v) for i, v in good.items()})  # per batch: a restart resumes here
            out.texts.update(good)
        if failed:
            out.llm_unavailable = out.llm_unavailable or dead >= CIRCUIT_BREAKER
            out.texts.update(google_fallback(texts, failed, fallback, src, dst))
            out.fallback.update(failed)
        progress(len(out.texts) / max(total, 1), f"sentence {len(out.texts)}/{total}{note()}")
    return out


def google_fallback(texts: list[str], ids: list[int], tr: TextTranslator, src: str, dst: str) -> dict[int, str]:
    got: dict[int, str] = {}
    for batch in pack([(i, texts[i]) for i in ids]):
        got.update(_translate_pack(tr, batch, src, dst))
    return got


def fix_flagged(texts: list[str], drafts: dict[int, str], llm: _LlmTranslator, glossary: list[Term], progress: Progress,
                cancel: threading.Event, batch_size: int = 40, sleep: Callable[[float], None] = time.sleep) -> tuple[dict[int, str], list[int]]:
    """LLM rewrite of only the sentences whose Google draft was flagged. Returns (accepted fixes, ids that kept the draft)."""
    flagged = [i for i in sorted(drafts) if flag_draft(texts[i], drafts[i], glossary)]
    system = system_prompt(FIX_STYLE, glossary)
    fixed: dict[int, str] = {}
    kept: list[int] = []
    for n, lo in enumerate(range(0, len(flagged), batch_size)):
        batch = flagged[lo:lo + batch_size]
        good, failed, _ = run_items(
            llm, system, batch,
            lambda ids: "\n".join(f"[{i}] EN: {_flat(texts[i])}\n    FA draft: {_flat(drafts[i])}" for i in ids),
            lambda i, fa: validate(texts[i], fa, glossary), cancel, sleep, lambda ids: sum(len(drafts[i]) for i in ids) // 2 + 20 * len(ids), attempts=2)
        fixed.update(good)
        kept += failed  # a failed fix never makes things worse: the draft stays
        progress(min((lo + len(batch)) / max(len(flagged), 1), 1.0), f"fix {min(lo + batch_size, len(flagged))}/{len(flagged)}")
    return fixed, kept


def shorten_cues(cues: list[Cue], llm: _LlmTranslator, cancel: threading.Event, limit: float = MAX_CPS, batch_size: int = 40,
                 sleep: Callable[[float], None] = time.sleep) -> tuple[list[Cue], int]:
    """Cheap second pass for cues that exceed the reading speed: only those cues are sent. Returns (cues, how many were shortened)."""
    slow = [i for i, c in enumerate(cues) if c.text.strip() not in ("", "…") and cps(c) > limit]
    if not slow:
        return cues, 0
    system = system_prompt(SHORTEN_STYLE, [])
    out = list(cues)
    changed = 0
    for lo in range(0, len(slow), batch_size):
        batch = slow[lo:lo + batch_size]
        max_chars = {i: max(8, int(limit * (cues[i].end - cues[i].start))) for i in batch}

        def check(i: int, fa: str) -> str | None:
            orig = cues[i].text
            return None if fa.strip() and len(fa.replace("\n", "")) < len(orig.replace("\n", "")) and validate(orig, fa) is None else "not_shorter"

        good, _, _ = run_items(
            llm, system, batch,
            lambda ids: "\n".join(json.dumps({"id": i, "fa": _flat(cues[i].text), "max_chars": max_chars[i]}, ensure_ascii=False) for i in ids),
            check, cancel, sleep, lambda ids: 30 * len(ids), attempts=2)
        for i, fa in good.items():
            out[i] = Cue(cues[i].start, cues[i].end, _wrap(fa, 42, 2))
            changed += 1
    return out, changed
