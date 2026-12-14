"""Word meanings (cached per translation provider) and the saved-vocabulary deck with spaced repetition."""
from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any, Callable

from ..adapters.db import Database
from ..adapters.translators import Translator
from ..domain.errors import Invalid, NotFound, Unavailable
from ..domain.srs import CardState, review

LOOKUP_TIMEOUT = 15.0  # seconds a popover waits for the provider before reporting "unavailable"
_WORD = re.compile(r"^[a-z][a-z'-]{0,39}$")
_EDGE = ".,;:!?\"“”()[]{}…—–"
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="lookup")


def normalize_word(raw: str) -> str:
    """Lower-case a clicked token and strip punctuation; reject anything that is not one English word."""
    w = raw.strip().strip(_EDGE).replace("’", "'").lower()
    if not _WORD.match(w):
        raise Invalid("Not an English word")
    return w


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class Vocabulary:
    def __init__(self, db: Database, translator: Callable[[], Translator], provider: Callable[[], str],
                 clock: Callable[[], float] = time.time) -> None:
        self.db, self._translator, self._provider, self._clock = db, translator, provider, clock
        self._flight: dict[str, threading.Lock] = {}
        self._flight_guard = threading.Lock()

    # ---- meanings ------------------------------------------------------
    def _cached(self, word: str, provider: str) -> str | None:
        with self.db.connect() as c:
            row = c.execute("SELECT meaning FROM word_cache WHERE word=? AND provider=?", (word, provider)).fetchone()
        return row["meaning"] if row else None

    def _translate(self, word: str) -> str:
        def call() -> str:
            out = self._translator().translate([word], [], [], "en", "fa")
            return (out[0] if out else "").strip()
        try:
            meaning = _POOL.submit(call).result(timeout=LOOKUP_TIMEOUT)
        except FutureTimeout as e:
            raise Unavailable("Translation timed out") from e
        except Exception as e:  # provider/network failure: never leak internals to the UI
            raise Unavailable("Translation is unavailable") from e
        if not meaning:
            raise Unavailable("No meaning found")
        return meaning

    def lookup(self, raw: str) -> dict[str, Any]:
        word = normalize_word(raw)
        provider = self._provider()
        hit = self._cached(word, provider)
        if hit is not None:
            return {"word": word, "meaning": hit, "cached": True}
        with self._flight_guard:  # single flight: concurrent clicks on one word hit the provider once
            lock = self._flight.setdefault(f"{provider}:{word}", threading.Lock())
        try:
            with lock:
                hit = self._cached(word, provider)
                if hit is not None:
                    return {"word": word, "meaning": hit, "cached": True}
                meaning = self._translate(word)
                with self.db.tx() as c:
                    c.execute("INSERT OR IGNORE INTO word_cache(word,provider,meaning) VALUES(?,?,?)", (word, provider, meaning))
                return {"word": word, "meaning": meaning, "cached": False}
        finally:
            with self._flight_guard:
                self._flight.pop(f"{provider}:{word}", None)

    # ---- deck ----------------------------------------------------------
    _SELECT = ("SELECT w.*, v.title AS video_title FROM vocabulary w LEFT JOIN videos v ON v.id=w.video_id")

    def save(self, word: str, meaning: str, sentence: str, sentence_fa: str, video_id: int | None, at: float) -> dict[str, Any]:
        """Idempotent: the same word from the same sentence of the same video is stored once."""
        word = normalize_word(word)
        with self.db.tx() as c:
            if video_id is not None and c.execute("SELECT 1 FROM videos WHERE id=?", (video_id,)).fetchone() is None:
                raise NotFound("Video not found")
            c.execute("INSERT INTO vocabulary(word,meaning,sentence,sentence_fa,video_id,at,due_at) VALUES(?,?,?,?,?,?,?) "
                      "ON CONFLICT DO NOTHING", (word, meaning, sentence, sentence_fa, video_id, max(0.0, at), int(self._clock())))
            row = c.execute(self._SELECT + " WHERE w.word=? AND COALESCE(w.video_id,0)=? AND w.sentence=?",
                            (word, video_id or 0, sentence)).fetchone()
        return dict(row)

    def list(self, q: str = "", due_only: bool = False, limit: int = 200, offset: int = 0) -> list[dict[str, Any]]:
        where, args = [], []
        if q:
            where.append("(w.word LIKE ? ESCAPE '\\' OR w.meaning LIKE ? ESCAPE '\\' OR w.sentence LIKE ? ESCAPE '\\')")
            args += [_like(q)] * 3
        if due_only:
            where.append("w.due_at<=?")
            args.append(int(self._clock()))
        sql = self._SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY " + (
            "w.due_at, w.id" if due_only else "w.id DESC") + " LIMIT ? OFFSET ?"
        args += [min(max(limit, 1), 500), max(offset, 0)]
        with self.db.connect() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def counts(self) -> dict[str, int]:
        with self.db.connect() as c:
            r = c.execute("SELECT COUNT(*) total, COALESCE(SUM(due_at<=?),0) due FROM vocabulary", (int(self._clock()),)).fetchone()
        return {"total": r["total"], "due": int(r["due"])}

    def delete(self, word_id: int) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM vocabulary WHERE id=?", (word_id,))  # deleting twice is fine

    def review(self, word_id: int, quality: int, seen_reps: int) -> dict[str, Any]:
        """Apply an answer once: `seen_reps` is the card's repetition count the client answered, so a retried
        or duplicated request (or an answer from a stale screen) leaves the schedule untouched."""
        with self.db.tx() as c:
            row = c.execute("SELECT * FROM vocabulary WHERE id=?", (word_id,)).fetchone()
            if row is None:
                raise NotFound("Word not found")
            applied = row["reps"] == seen_reps
            if applied:
                nxt = review(CardState(row["ease"], row["interval_days"], row["reps"], row["due_at"]), quality, int(self._clock()))
                c.execute("UPDATE vocabulary SET ease=?, interval_days=?, reps=?, due_at=? WHERE id=?",
                          (nxt.ease, nxt.interval_days, nxt.reps, nxt.due_at, word_id))
                c.execute("INSERT INTO review_log(at,word_id,quality) VALUES(?,?,?)", (int(self._clock()), word_id, quality))  # same transaction, only applied answers
            row = c.execute(self._SELECT + " WHERE w.id=?", (word_id,)).fetchone()
        return {"applied": applied, "card": dict(row)}


