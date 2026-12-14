"""Sentence-level translation for the free Google provider.

Cues are merged into sentences, many sentences are packed into one request as numbered lines, the translated
sentence is redistributed over the original cues (timing untouched) and results are cached by text hash.
"""
from __future__ import annotations

import hashlib
import re
import threading
from typing import Callable, Protocol

from ..adapters.db import Database
from ..adapters.translators import TranslationError
from ..domain.errors import Cancelled
from ..domain.subtitles import Cue, _wrap

MAX_REQUEST_CHARS = 4500
_END = re.compile(r"[.!?؟…][\"')\]]*$")
_CLAUSE_END = re.compile(r"[,;:،؛.!?؟…][\"')\]]*$")
_NUM = re.compile(r"^\s*(\d+)\s*[.)\-:]\s*(.*)$")


class TextTranslator(Protocol):
    def translate(self, lines: list[str], before: list[str], after: list[str], src: str, dst: str) -> list[str]: ...


class TranslationCache:
    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def key(text: str, src: str, dst: str, provider: str) -> str:
        return hashlib.sha256(f"{provider}|{src}|{dst}|{text}".encode()).hexdigest()

    def get_many(self, keys: list[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        with self.db.connect() as c:
            for i in range(0, len(keys), 500):
                chunk = keys[i:i + 500]
                q = ",".join("?" * len(chunk))
                out.update({r["key"]: r["text"] for r in c.execute(f"SELECT key, text FROM tcache WHERE key IN ({q})", chunk)})
        return out

    def put_many(self, items: dict[str, tuple[str, str]]) -> None:
        with self.db.tx() as c:
            c.executemany("INSERT OR REPLACE INTO tcache(key, provider, text) VALUES(?,?,?)", [(k, p, t) for k, (p, t) in items.items()])


def group_sentences(cues: list[Cue], max_gap: float = 1.0, max_cues: int = 6, max_chars: int = 280) -> list[list[int]]:
    """Indexes of consecutive cues forming one sentence (punctuation, long pause or size limits end it)."""
    groups: list[list[int]] = []
    cur: list[int] = []
    chars = 0
    for i, c in enumerate(cues):
        if cur and (c.start - cues[cur[-1]].end > max_gap or len(cur) >= max_cues or chars + len(c.text) > max_chars):
            groups.append(cur); cur, chars = [], 0
        cur.append(i); chars += len(c.text) + 1
        if _END.search(c.text.strip()):
            groups.append(cur); cur, chars = [], 0
    if cur:
        groups.append(cur)
    return groups


def distribute(text: str, cues: list[Cue], max_line: int = 42) -> list[str]:
    """Split translated `text` over `cues` in proportion to their durations; wrap to at most two lines."""
    words = text.split()
    k = len(cues)
    if k == 1 or len(words) <= 1:
        return [_wrap(text, max_line, 2)] + ([""] * (k - 1)) if k == 1 else _spread(words, k, max_line)
    weights = [max(c.end - c.start, 0.05) for c in cues]
    total = sum(weights)
    parts: list[str] = []
    done = 0
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        upto = len(words) if i == k - 1 else _snap(words, max(done, round(len(words) * acc / total)), done)
        parts.append(" ".join(words[done:upto]))
        done = upto
    return [_wrap(p, max_line, 2) if p else "…" for p in parts]


def _snap(words: list[str], cut: int, floor: int, reach: int = 2) -> int:
    """Move a proportional cut to a nearby clause end (comma, semicolon...) so a phrase is not split."""
    for d in sorted(range(-reach, reach + 1), key=abs):
        j = cut + d
        if floor < j < len(words) and _CLAUSE_END.search(words[j - 1]):
            return j
    return cut


def _spread(words: list[str], k: int, max_line: int) -> list[str]:
    out = [" ".join(words)] + ["…"] * (k - 1)
    return [_wrap(o, max_line, 2) for o in out]


def pack(items: list[tuple[int, str]], limit: int = MAX_REQUEST_CHARS) -> list[list[tuple[int, str]]]:
    packs: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    size = 0
    for it in items:
        cost = len(it[1]) + 8
        if cur and size + cost > limit:
            packs.append(cur); cur, size = [], 0
        cur.append(it); size += cost
    if cur:
        packs.append(cur)
    return packs


def _translate_pack(tr: TextTranslator, items: list[tuple[int, str]], src: str, dst: str) -> dict[int, str]:
    """Send numbered lines; verify every number comes back exactly once, else retry with smaller packs."""
    lines = [f"{n + 1}. {t.replace(chr(10), ' ')}" for n, (_, t) in enumerate(items)]
    got = tr.translate(lines, [], [], src, dst)
    found: dict[int, str] = {}
    for ln in got:
        m = _NUM.match(ln)
        if m:
            found[int(m.group(1))] = m.group(2).strip()
        elif found:  # a wrapped continuation line belongs to the previous number
            found[max(found)] += " " + ln.strip()
    if sorted(found) == list(range(1, len(items) + 1)) and all(found.values()):
        return {items[n - 1][0]: v for n, v in found.items()}
    if len(items) == 1:
        raise TranslationError("google_bad_response")
    mid = len(items) // 2
    return {**_translate_pack(tr, items[:mid], src, dst), **_translate_pack(tr, items[mid:], src, dst)}


def sentence_texts(cues: list[Cue]) -> tuple[list[list[int]], list[str]]:
    """Sentence groups (cue indexes) and each sentence's text on one line."""
    groups = group_sentences(cues)
    return groups, [" ".join(cues[i].text.replace("\n", " ") for i in g) for g in groups]


def translate_texts(texts: list[str], tr: TextTranslator, cache: TranslationCache, provider: str, src: str, dst: str,
                    progress: Callable[[float, str], None], cancel: threading.Event) -> dict[int, str]:
    """Cached, resumable sentence translation (Google style numbered packs). Returns {sentence index: translation}."""
    keys = [cache.key(t, src, dst, provider) for t in texts]
    cached = cache.get_many(keys)
    result: dict[int, str] = {i: cached[k] for i, k in enumerate(keys) if k in cached}
    todo = [(i, t) for i, t in enumerate(texts) if i not in result]
    total = len(texts)
    progress(len(result) / total, f"sentence {len(result)}/{total}")
    for batch in pack(todo):
        if cancel.is_set():
            raise Cancelled()
        out = _translate_pack(tr, batch, src, dst)
        cache.put_many({keys[i]: (provider, v) for i, v in out.items()})  # persisted per request: restarts resume instantly
        result.update(out)
        progress(len(result) / total, f"sentence {len(result)}/{total}")
    return result


def apply_sentences(cues: list[Cue], groups: list[list[int]], result: dict[int, str]) -> list[Cue]:
    """Spread each translated sentence over its cues; the cue timing is untouched."""
    new = [Cue(c.start, c.end, c.text) for c in cues]
    for i, g in enumerate(groups):
        for idx, txt in zip(g, distribute(result[i], [cues[x] for x in g])):
            new[idx] = Cue(cues[idx].start, cues[idx].end, txt)
    return new


def translate_cues_by_sentence(cues: list[Cue], tr: TextTranslator, cache: TranslationCache, provider: str, src: str, dst: str,
                               progress: Callable[[float, str], None], cancel: threading.Event) -> list[Cue]:
    groups, texts = sentence_texts(cues)
    return apply_sentences(cues, groups, translate_texts(texts, tr, cache, provider, src, dst, progress, cancel))
