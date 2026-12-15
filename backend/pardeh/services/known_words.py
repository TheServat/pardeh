"""Known-word list, per-word status and the per-video comprehension score (cached, invalidated by signature)."""
from __future__ import annotations

from typing import Any

from ..adapters.db import Database
from ..domain.errors import NotFound
from ..domain.lemma import lemma, words
from ..domain.subtitles import parse_cues
from .library import Library
from .vocabulary import normalize_word


class KnownWords:
    def __init__(self, db: Database, lib: Library) -> None:
        self.db, self.lib = db, lib

    # ---- the list ------------------------------------------------------
    def mark(self, word: str) -> str:
        """Idempotent: marking a known word again changes nothing."""
        key = lemma(normalize_word(word))
        with self.db.tx() as c:
            c.execute("INSERT OR IGNORE INTO known_words(lemma) VALUES(?)", (key,))
        return key

    def unmark(self, word: str) -> str:
        key = lemma(normalize_word(word))
        with self.db.tx() as c:
            c.execute("DELETE FROM known_words WHERE lemma=?", (key,))
        return key

    def list(self, q: str = "", limit: int = 200, offset: int = 0) -> list[str]:
        """Known lemmas, alphabetical (optionally those containing `q`)."""
        esc = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        with self.db.connect() as c:
            return [r["lemma"] for r in c.execute("SELECT lemma FROM known_words WHERE lemma LIKE ? ESCAPE '\\' ORDER BY lemma LIMIT ? OFFSET ?",
                                                  (f"%{esc}%", min(max(limit, 1), 1000), max(offset, 0)))]

    def count(self) -> int:
        with self.db.connect() as c:
            return c.execute("SELECT COUNT(*) n FROM known_words").fetchone()["n"]

    def _known(self, c) -> set[str]:
        return {r["lemma"] for r in c.execute("SELECT lemma FROM known_words")}

    def _learning(self, c) -> set[str]:
        return {lemma(r["word"]) for r in c.execute("SELECT DISTINCT word FROM vocabulary")}

    # ---- tokens of a video --------------------------------------------
    def _tokens(self, video_id: int) -> list[str]:
        if self.lib.subtitle_info(video_id, "en") is None:
            return []
        out: list[str] = []
        for cue in parse_cues(self.lib.subtitle_file(video_id, "en").read_text("utf-8")):
            out += words(cue.text)
        return out

    def statuses(self, video_id: int) -> dict[str, str]:
        """Distinct lower-cased English tokens of the video -> new | learning | known (known wins)."""
        self.lib.raw_video(video_id)
        toks = {t.lower().replace("’", "'") for t in self._tokens(video_id)}
        with self.db.connect() as c:
            known, learning = self._known(c), self._learning(c)
        return {t: "known" if lemma(t) in known else "learning" if lemma(t) in learning else "new" for t in toks}

    # ---- comprehension -------------------------------------------------
    def _signature(self, video_id: int, c) -> str | None:
        info = self.lib.subtitle_info(video_id, "en")
        if info is None:
            return None
        st = self.lib.subtitle_file(video_id, "en").stat()
        k = c.execute("SELECT COUNT(*) n, COALESCE(MAX(rowid),0) m FROM known_words").fetchone()
        return f"{st.st_mtime_ns}:{st.st_size}:{info['kind']}:{k['n']}:{k['m']}"

    def comprehension(self, video_id: int) -> dict[str, Any]:
        """known tokens / all tokens of the English track; recomputed only when the track or the known words changed."""
        self.lib.raw_video(video_id)
        with self.db.connect() as c:
            sig = self._signature(video_id, c)
            if sig is None:
                return {"percent": None, "known": 0, "total": 0}
            row = c.execute("SELECT known, total, sig FROM video_comprehension WHERE video_id=?", (video_id,)).fetchone()
            if row and row["sig"] == sig:
                return self._shape(row["known"], row["total"])
            known_set = self._known(c)
        toks = self._tokens(video_id)
        known = sum(1 for t in toks if lemma(t) in known_set)
        with self.db.tx() as c:
            if c.execute("SELECT 1 FROM videos WHERE id=?", (video_id,)).fetchone():
                c.execute("INSERT INTO video_comprehension(video_id,known,total,sig) VALUES(?,?,?,?) ON CONFLICT(video_id) DO UPDATE SET "
                          "known=excluded.known, total=excluded.total, sig=excluded.sig", (video_id, known, len(toks), sig))
        return self._shape(known, len(toks))

    @staticmethod
    def _shape(known: int, total: int) -> dict[str, Any]:
        return {"percent": round(100 * known / total) if total else None, "known": known, "total": total}

    def library(self) -> dict[int, int | None]:
        with self.db.connect() as c:
            ids = [r["video_id"] for r in c.execute("SELECT DISTINCT video_id FROM subtitles WHERE lang='en'")]
        out: dict[int, int | None] = {}
        for vid in ids:
            try:
                out[vid] = self.comprehension(vid)["percent"]
            except (NotFound, OSError):
                continue
        return out
