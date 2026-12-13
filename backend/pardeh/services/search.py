"""Full-text search over every subtitle cue (SQLite FTS5, Persian and English).

The index is written inside the same transaction that saves a subtitle track (`replace_cues`), so it can never
disagree with the track. Existing libraries are indexed by `backfill`, which is idempotent and never overwrites a
track that was indexed in the meantime.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
from typing import Any

from ..adapters.db import Database
from ..domain.subtitles import Cue

log = logging.getLogger("pardeh.search")
# 1:1 character map (so match offsets in the normalised text apply to the original): Arabic letter forms -> Persian,
# Arabic-Indic and Persian digits -> ASCII, ZWNJ and control marks -> space.
_MAP = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "‌": " ", "‍": " ", "\x02": " ", "\x03": " ",
                      **{chr(0x0660 + i): str(i) for i in range(10)}, **{chr(0x06F0 + i): str(i) for i in range(10)}})
_WORD = re.compile(r"\w+", re.UNICODE)
MAX_TERMS = 8
MAX_HITS_PER_VIDEO = 5
MAX_VIDEOS = 40
SCAN_LIMIT = 400  # best-ranked cues examined before grouping per video


def normalize(text: str) -> str:
    return text.translate(_MAP)


def replace_cues(conn: sqlite3.Connection, video_id: int, lang: str, cues: list[Cue]) -> None:
    """Replace the indexed cues of one track. Call inside the transaction that saves the track."""
    conn.execute("DELETE FROM cues WHERE video_id=? AND lang=?", (video_id, lang))
    conn.executemany("INSERT INTO cues(video_id,lang,start,text,norm) VALUES(?,?,?,?,?)",
                     [(video_id, lang, c.start, c.text, normalize(c.text)) for c in cues if c.text.strip()])


def delete_cues(conn: sqlite3.Connection, video_id: int, lang: str) -> None:
    conn.execute("DELETE FROM cues WHERE video_id=? AND lang=?", (video_id, lang))


def build_match(query: str) -> tuple[str, list[str]]:
    """Turn free user text into a safe FTS5 expression (every term quoted, the last one a prefix) plus the terms."""
    terms = _WORD.findall(normalize(query))[:MAX_TERMS]
    if not terms:
        return "", []
    parts = [f'"{t}"' for t in terms]
    parts[-1] += "*"
    return " ".join(parts), terms


def highlight(text: str, terms: list[str]) -> list[dict[str, Any]]:
    """Split `text` into segments marking where the search terms (prefix match) occur."""
    norm = normalize(text)
    spans: list[tuple[int, int]] = []
    for t in terms:
        for m in re.finditer(r"(?<!\w)" + re.escape(t) + r"\w*", norm, re.IGNORECASE):
            spans.append((m.start(), m.end()))
    merged: list[list[int]] = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out, pos = [], 0
    for a, b in merged:
        if a > pos:
            out.append({"text": text[pos:a], "hit": False})
        out.append({"text": text[a:b], "hit": True})
        pos = b
    if pos < len(text):
        out.append({"text": text[pos:], "hit": False})
    return out or [{"text": text, "hit": False}]


class SearchIndex:
    def __init__(self, db: Database, read_track) -> None:
        """`read_track(video_id, lang) -> list[Cue]` reads a stored subtitle file (injected: no dependency on Library)."""
        self.db, self._read = db, read_track
        self._lock = threading.Lock()
        self._running = False

    # ---- query -------------------------------------------------------------------
    def search(self, query: str, lang: str = "", limit: int = MAX_VIDEOS) -> dict[str, Any]:
        match, terms = build_match(query)
        indexing = self.pending() > 0
        if indexing:
            self.start_backfill()  # also heals an index lost to a database self-repair
        if not match:
            return {"query": query, "indexing": indexing, "groups": []}
        langs = {"fa": ("fa", "fa-yt"), "en": ("en",)}.get(lang)
        sql = ("SELECT c.video_id, c.lang, c.start, c.text, v.title, v.thumb_path IS NOT NULL AS has_thumb FROM cue_fts f "
               "JOIN cues c ON c.id=f.rowid JOIN videos v ON v.id=c.video_id WHERE cue_fts MATCH ?")
        args: list[Any] = [match]
        if langs:
            sql += f" AND c.lang IN ({','.join('?' * len(langs))})"
            args += list(langs)
        sql += " ORDER BY f.rank LIMIT ?"
        args.append(SCAN_LIMIT)
        with self.db.connect() as c:
            try:
                rows = c.execute(sql, args).fetchall()
            except sqlite3.OperationalError:  # a malformed expression must never become a 500
                rows = []
        groups: dict[int, dict[str, Any]] = {}
        for r in rows:
            g = groups.get(r["video_id"])
            if g is None:
                if len(groups) >= min(max(limit, 1), MAX_VIDEOS):
                    continue
                g = groups[r["video_id"]] = {"video_id": r["video_id"], "title": r["title"], "has_thumb": bool(r["has_thumb"]),
                                             "total_hits": 0, "hits": []}
            g["total_hits"] += 1
            if len(g["hits"]) < MAX_HITS_PER_VIDEO:
                g["hits"].append({"lang": r["lang"], "start": r["start"], "segments": highlight(r["text"], terms)})
        for g in groups.values():
            g["hits"].sort(key=lambda h: h["start"])
        return {"query": query, "indexing": indexing, "groups": list(groups.values())}

    # ---- backfill ----------------------------------------------------------------
    def _unindexed(self) -> list[tuple[int, str]]:
        with self.db.connect() as c:
            return [(r["video_id"], r["lang"]) for r in c.execute(
                "SELECT s.video_id, s.lang FROM subtitles s WHERE NOT EXISTS "
                "(SELECT 1 FROM cues c WHERE c.video_id=s.video_id AND c.lang=s.lang)")]

    def pending(self) -> int:
        return len(self._unindexed())

    def backfill(self) -> int:
        """Index every stored track that has no cues yet. Safe to run concurrently with saves and with itself."""
        done = 0
        for video_id, lang in self._unindexed():
            try:
                cues = self._read(video_id, lang)
            except Exception as e:  # a missing or corrupt file must not stop the rest
                log.warning("cannot index %s/%s: %s", video_id, lang, type(e).__name__)
                continue
            with self.db.tx() as c:
                if c.execute("SELECT 1 FROM cues WHERE video_id=? AND lang=? LIMIT 1", (video_id, lang)).fetchone():
                    continue  # saved (and indexed) while we were reading the file: the newer index wins
                if c.execute("SELECT 1 FROM subtitles WHERE video_id=? AND lang=?", (video_id, lang)).fetchone() is None:
                    continue
                replace_cues(c, video_id, lang, cues)
                done += 1
        return done

    def start_backfill(self) -> bool:
        """Run `backfill` in a background thread; single-flight."""
        with self._lock:
            if self._running:
                return False
            self._running = True

        def work() -> None:
            try:
                self.backfill()
            except Exception:
                log.exception("search backfill failed")
            finally:
                with self._lock:
                    self._running = False

        threading.Thread(target=work, name="search-backfill", daemon=True).start()
        return True

