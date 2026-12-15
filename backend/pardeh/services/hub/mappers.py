"""Collection mappers: how local tables become Hub records and back.

A mapper knows one collection. `snapshot(scope)` reads the *current* local state of one scope (the thing a trigger marked
dirty) as `{natural key: record data}`; `None` means "cannot be decided now" (for example the video is not in this library),
`{}` means "nothing exists any more" (tombstones follow). `apply` writes a record received from the Hub and `remove` handles a
tombstone. Remote data is validated with the pydantic models below before it touches the database (trust boundary), and
only YouTube videos are synced (`video_ref` = "yt:<id>").

Data shapes are documented in docs/hub.md ("Client data shapes"); extra fields beyond the Hub's own schema are harmless there.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from typing import Annotated, Any, Callable

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from ...domain.errors import Invalid
from ..settings import SettingsStore
from .store import record_id

YT = re.compile(r"^[A-Za-z0-9_-]{11}$")
LANGS = ("fa", "en", "fa-yt")
LIB_LANGS = ("en", "fa")
LIB_KINDS = ("generated", "translated", "edited", "uploaded", "community", "synced")  # tracks the user made or chose (not YouTube's own)
MAX_TRACK_BYTES = 3 * 1024 * 1024
# Settings that follow the user between computers. Everything machine specific (paths, cookies, GPU, LAN, the Hub switches
# themselves) stays out, and so does anything that could be a secret (keys never live in settings.json anyway).
SYNCED_SETTINGS = ("ui_language", "default_sub_langs", "download_max_height", "translation_provider", "translation_mode",
                   "translate_sentence_batch", "translate_glossary", "shorten_long_cues", "max_cps", "persian_digits",
                   "polish_with_llm", "polish_provider", "openrouter_model", "gemini_model", "ollama_model", "summary_provider",
                   "summary_lang", "summary_length", "subscription_check_hours", "task_models", "translate_batch_size")


def video_ref(yt: str) -> str:
    return f"yt:{yt}"


def yt_of(ref: str | None) -> str | None:
    if ref and ref.startswith("yt:") and YT.match(ref[3:]):
        return ref[3:]
    return None


@dataclass
class Env:
    settings: SettingsStore
    read_track: Callable[[int, str], str | None]  # (video_id, lang) -> WebVTT text, None when unavailable
    device_id: str = ""


Str = Annotated[str, StringConstraints(max_length=2000)]


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore")


class VocabData(_M):
    word: str = Field(min_length=1, max_length=120)
    translation: str | None = Field(default=None, max_length=1000)
    context: str | None = Field(default=None, max_length=2000)
    video_ref: str | None = Field(default=None, max_length=300)
    sentence_fa: str | None = Field(default=None, max_length=2000)
    at_s: float = Field(default=0, ge=0, le=1e7)
    ease: float = Field(default=2.5, ge=1.0, le=5.0)
    interval_days: int = Field(default=0, ge=0, le=100000)
    reps: int = Field(default=0, ge=0, le=100000)
    due_at: int = Field(default=0, ge=0)
    created_at: int | None = Field(default=None, ge=0)


class KnownData(_M):
    word: str = Field(min_length=1, max_length=120)
    known: bool


class ReviewData(_M):
    card_id: str = Field(max_length=64)
    rating: int = Field(ge=1, le=4)
    reviewed_at: int = Field(ge=0)
    word: str | None = Field(default=None, max_length=120)


class BookmarkData(_M):
    video_ref: str
    position_s: float = Field(ge=0, le=1e6)
    label: str | None = Field(default=None, max_length=300)


class PositionData(_M):
    video_ref: str
    position_s: float = Field(ge=0, le=1e7)
    watched: bool
    duration_s: float | None = Field(default=None, ge=0)


class WatchData(_M):
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    seconds: int = Field(ge=0, le=86400)


class PlaylistItem(_M):
    video_ref: str = Field(max_length=300)
    title: str | None = Field(default=None, max_length=300)


class PlaylistData(_M):
    title: str = Field(min_length=1, max_length=200)
    items: list[PlaylistItem] = Field(max_length=500)
    source_url: str | None = Field(default=None, max_length=600)


class OffsetData(_M):
    video_ref: str
    lang: str = Field(default="fa", max_length=8)
    offset_ms: int = Field(ge=-120000, le=120000)


class ForkData(_M):
    video_ref: str
    track: str = Field(max_length=40, pattern=r"^subtitle:[a-z-]{2,8}$")
    revision_id: int = Field(ge=1)
    track_id: int = Field(default=0, ge=0)


class GlossData(_M):
    video_ref: str
    term: str = Field(min_length=1, max_length=80)
    translation: str | None = Field(default=None, max_length=80)
    keep: bool = False


class SubData(_M):
    kind: str = Field(pattern=r"^(channel|playlist)$")
    url: str = Field(max_length=600)
    title: str | None = Field(default=None, max_length=300)
    max_height: int = Field(default=720, ge=144, le=4320)
    auto_subs: bool = True
    translate: bool = False
    paused: bool = False


class SettingData(_M):
    key: str
    value: Any


def _video(c: sqlite3.Connection, yt: str) -> sqlite3.Row | None:
    return c.execute("SELECT * FROM videos WHERE youtube_id=?", (yt,)).fetchone()


class Mapper:
    """Base class. Subclasses override what they need; the defaults describe the common single-record cases."""
    name = ""
    model: type[BaseModel] | None = None
    append_only = False
    per_device = False  # records are authored per device (watch_time): a device only ever tombstones its own

    def scopes(self, c: sqlite3.Connection, env: Env) -> list[str]:
        return []

    def snapshot(self, c: sqlite3.Connection, scope: str, env: Env) -> dict[str, dict] | None:
        return {}

    def scope_of(self, c: sqlite3.Connection, data: dict) -> str | None:
        """The scope (as the triggers name it) a received record belongs to, or None when it has none here."""
        return None

    def key_of(self, c: sqlite3.Connection, data: dict, device: str) -> str:
        """The local natural key of a received record (what `remove` needs later); defaults to the scope."""
        return self.scope_of(c, data) or ""

    def apply(self, c: sqlite3.Connection, data: dict, env: Env, device: str) -> bool:
        """Write a received record. False = cannot be applied yet (kept pending until its video exists)."""
        return True

    def remove(self, c: sqlite3.Connection, key: str, scope: str, env: Env, device: str) -> None:
        """Apply a received tombstone."""

    def parse(self, data: dict) -> dict | None:
        if self.model is None:
            return data
        try:
            return self.model.model_validate(data).model_dump()
        except ValidationError:
            return None

    def rid(self, key: str) -> str:
        return record_id(self.name, key)


class VideoMapper(Mapper):
    """Records that belong to one YouTube video; the scope is its YouTube id."""

    def scopes(self, c, env):
        return [r["youtube_id"] for r in c.execute("SELECT youtube_id FROM videos WHERE youtube_id IS NOT NULL")]

    def snapshot(self, c, scope, env):
        v = _video(c, scope)
        if v is None:
            return None  # video not in this library: nothing to say about it (a deleted video must not delete its records elsewhere)
        return {} if v["no_sync"] else self.rows(c, v, env)

    def rows(self, c, v: sqlite3.Row, env: Env) -> dict[str, dict]:
        raise NotImplementedError

    def scope_of(self, c, data):
        return yt_of(data.get("video_ref"))

    def apply(self, c, data, env, device):
        yt = self.scope_of(c, data)
        v = _video(c, yt) if yt else None
        if v is None or v["no_sync"]:
            return v is not None  # no_sync: drop; missing video: keep pending
        self.write(c, v, data, env)
        return True

    def write(self, c, v: sqlite3.Row, data: dict, env: Env) -> None:
        raise NotImplementedError

    def remove(self, c, key, scope, env, device):
        v = _video(c, scope)
        if v is not None:
            self.delete(c, v, key)

    def delete(self, c, v: sqlite3.Row, key: str) -> None:
        raise NotImplementedError


class Vocabulary(Mapper):
    name, model = "vocabulary", VocabData

    def key_of(self, c, data, device):
        yt = yt_of(data.get("video_ref"))
        v = _video(c, yt) if yt else None
        return self.key(data["word"], yt if v and not v["no_sync"] else None, data.get("context") or "")

    def scopes(self, c, env):
        return [r["w"] for r in c.execute("SELECT DISTINCT lower(word) w FROM vocabulary")]

    @staticmethod
    def key(word: str, yt: str | None, sentence: str) -> str:
        return f"{word.lower()}|{yt or ''}|{sentence}"

    def snapshot(self, c, scope, env):
        out = {}
        for r in c.execute("SELECT w.*, v.youtube_id yt, v.no_sync ns FROM vocabulary w LEFT JOIN videos v ON v.id=w.video_id WHERE w.word=?", (scope,)):
            yt = r["yt"] if r["yt"] and not r["ns"] else None  # a "do not sync" video is not even named
            sentence = r["sentence"][:2000]
            d = {"word": r["word"].lower(), "lang": "en", "translation": r["meaning"][:1000], "context": sentence, "sentence_fa": r["sentence_fa"][:2000],
                 "at_s": round(r["at"], 1), "ease": r["ease"], "interval_days": r["interval_days"], "reps": r["reps"], "due_at": r["due_at"],
                 "created_at": c.execute("SELECT CAST(strftime('%s', ?) AS INTEGER) t", (r["created_at"],)).fetchone()["t"] or 0}
            if yt:
                d["video_ref"] = video_ref(yt)
            out[self.key(r["word"], yt, sentence)] = d
        return out

    def scope_of(self, c, data):
        return str(data.get("word", "")).lower() or None

    def apply(self, c, data, env, device):
        yt = yt_of(data.get("video_ref"))
        v = _video(c, yt) if yt else None
        vid, sentence = (v["id"] if v and not v["no_sync"] else None), data.get("context") or ""
        row = c.execute("SELECT id FROM vocabulary WHERE word=? AND COALESCE(video_id,0)=? AND sentence=?", (data["word"], vid or 0, sentence)).fetchone()
        vals = (data.get("translation") or "", data.get("sentence_fa") or "", data["at_s"], data["ease"], data["interval_days"], data["reps"], data["due_at"])
        if row:
            c.execute("UPDATE vocabulary SET meaning=?, sentence_fa=?, at=?, ease=?, interval_days=?, reps=?, due_at=? WHERE id=?", (*vals, row["id"]))
        else:
            c.execute("INSERT INTO vocabulary(meaning,sentence_fa,at,ease,interval_days,reps,due_at,word,sentence,video_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (*vals, data["word"].lower(), sentence, vid))
        return True

    def remove(self, c, key, scope, env, device):
        word, yt, sentence = key.split("|", 2)
        v = _video(c, yt) if yt else None
        c.execute("DELETE FROM vocabulary WHERE word=? AND COALESCE(video_id,0)=? AND sentence=?", (word, v["id"] if v else 0, sentence))


class KnownWords(Mapper):
    name, model = "known_words", KnownData

    def scopes(self, c, env):
        return [r["lemma"] for r in c.execute("SELECT lemma FROM known_words")]

    def snapshot(self, c, scope, env):
        return {scope: {"word": scope, "lang": "en", "known": True}} if c.execute("SELECT 1 FROM known_words WHERE lemma=?", (scope,)).fetchone() else {}

    def scope_of(self, c, data):
        return str(data.get("word", "")).lower() or None

    def apply(self, c, data, env, device):
        word = data["word"].lower()
        if data["known"]:
            c.execute("INSERT OR IGNORE INTO known_words(lemma) VALUES(?)", (word,))
        else:
            c.execute("DELETE FROM known_words WHERE lemma=?", (word,))
        return True

    def remove(self, c, key, scope, env, device):
        c.execute("DELETE FROM known_words WHERE lemma=?", (key,))


class ReviewLog(Mapper):
    """Flashcard answers: append-only events (the Hub refuses to change or delete them)."""
    name, model, append_only = "review_log", ReviewData, True

    def key_of(self, c, data, device):
        return f"{data['reviewed_at']}|{data['card_id']}"

    def scopes(self, c, env):
        return [str(r["id"]) for r in c.execute("SELECT id FROM review_log")]

    def snapshot(self, c, scope, env):
        r = c.execute("SELECT l.*, w.word, w.sentence, v.youtube_id yt, v.no_sync ns FROM review_log l JOIN vocabulary w ON w.id=l.word_id "
                      "LEFT JOIN videos v ON v.id=w.video_id WHERE l.id=?", (scope,)).fetchone()
        if r is None:
            return None  # the word was deleted: the event has no card to belong to
        yt = r["yt"] if r["yt"] and not r["ns"] else None
        card = record_id("vocabulary", Vocabulary.key(r["word"], yt, r["sentence"][:2000]))
        return {f"{r['at']}|{card}": {"card_id": card, "rating": r["quality"] + 1, "reviewed_at": r["at"], "word": r["word"].lower()}}

    def apply(self, c, data, env, device):
        row = c.execute("SELECT id FROM vocabulary WHERE word=? ORDER BY id LIMIT 1", (data.get("word") or "",)).fetchone()
        wid = row["id"] if row else None
        if c.execute("SELECT 1 FROM review_log WHERE at=? AND word_id IS ? AND quality=?", (data["reviewed_at"], wid, data["rating"] - 1)).fetchone() is None:
            c.execute("INSERT INTO review_log(at,word_id,quality) VALUES(?,?,?)", (data["reviewed_at"], wid, data["rating"] - 1))
        return True


class Bookmarks(VideoMapper):
    name, model = "bookmarks", BookmarkData

    def key_of(self, c, data, device):
        return str(round(data["position_s"] * 10) * 100)

    def rows(self, c, v, env):
        return {str(r["at_ms"]): {"video_ref": video_ref(v["youtube_id"]), "position_s": r["at_ms"] / 1000, "label": r["note"][:300]}
                for r in c.execute("SELECT at_ms, note FROM bookmarks WHERE video_id=?", (v["id"],))}

    def write(self, c, v, data, env):
        at_ms = round(data["position_s"] * 10) * 100
        c.execute("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,?,?) ON CONFLICT(video_id,at_ms) DO UPDATE SET note=excluded.note",
                  (v["id"], at_ms, (data.get("label") or "")[:500]))

    def delete(self, c, v, key):
        c.execute("DELETE FROM bookmarks WHERE video_id=? AND at_ms=?", (v["id"], int(key)))


class Positions(VideoMapper):
    name, model = "positions", PositionData

    def key_of(self, c, data, device):
        return self.scope_of(c, data) or ""

    def rows(self, c, v, env):
        if v["position"] <= 0 and not v["watched_at"]:
            return {}
        d = {"video_ref": video_ref(v["youtube_id"]), "position_s": round(v["position"], 1), "watched": bool(v["watched_at"])}
        if v["duration"] > 0:
            d["duration_s"] = round(v["duration"], 1)
        return {v["youtube_id"]: d}

    def write(self, c, v, data, env):
        c.execute("UPDATE videos SET position=?, position_at=CAST(strftime('%s','now') AS INTEGER), "
                  "watched_at=CASE WHEN ? THEN COALESCE(watched_at, CAST(strftime('%s','now') AS INTEGER)) ELSE NULL END WHERE id=?",
                  (data["position_s"], 1 if data["watched"] else 0, v["id"]))

    def delete(self, c, v, key):
        c.execute("UPDATE videos SET position=0, watched_at=NULL WHERE id=?", (v["id"],))


class WatchTime(Mapper):
    """Seconds watched per day. One record per day and device; the statistics add the other devices' rows to this one's."""
    name, model, per_device = "watch_time", WatchData, True

    def key_of(self, c, data, device):
        return f"{device}|{data['day']}"

    def scopes(self, c, env):
        return [r["day"] for r in c.execute("SELECT DISTINCT day FROM watch_days")]

    def snapshot(self, c, scope, env):
        s = c.execute("SELECT SUM(seconds) s FROM watch_days WHERE day=?", (scope,)).fetchone()["s"]
        return {f"{env.device_id}|{scope}": {"day": scope, "seconds": min(int(round(s)), 86400)}} if s else {}

    def scope_of(self, c, data):
        return data.get("day")

    def apply(self, c, data, env, device):
        if device != env.device_id:  # our own earlier record coming back: the local table is the source
            c.execute("INSERT INTO hub_remote_watch(day,device_id,seconds) VALUES(?,?,?) ON CONFLICT(day,device_id) DO UPDATE SET seconds=excluded.seconds",
                      (data["day"], device, data["seconds"]))
        return True

    def remove(self, c, key, scope, env, device):
        c.execute("DELETE FROM hub_remote_watch WHERE day=? AND device_id=?", (scope, device))


class Playlists(Mapper):
    name, model = "playlists", PlaylistData

    def key_of(self, c, data, device):
        return self.key(data["title"], data.get("source_url"))

    def scopes(self, c, env):
        return ["p" + str(r["id"]) for r in c.execute("SELECT id FROM playlists")]

    @staticmethod
    def key(name: str, source_url: str | None) -> str:
        return source_url or "name:" + name.strip().lower()

    def snapshot(self, c, scope, env):
        p = c.execute("SELECT * FROM playlists WHERE id=?", (scope[1:],)).fetchone()
        if p is None:
            return {}
        items = [{"video_ref": video_ref(r["youtube_id"]), "title": r["title"][:300]} for r in c.execute(
            "SELECT v.youtube_id, v.title FROM playlist_items i JOIN videos v ON v.id=i.video_id WHERE i.playlist_id=? AND v.youtube_id IS NOT NULL "
            "AND v.no_sync=0 ORDER BY i.position LIMIT 500", (p["id"],))]
        d = {"title": p["name"][:200], "items": items}
        if p["source_url"] and len(p["source_url"]) <= 600:
            d["source_url"] = p["source_url"]
        return {self.key(p["name"], d.get("source_url")): d}

    def scope_of(self, c, data):
        row = self._find(c, self.key(data.get("title", ""), data.get("source_url")))
        return f"p{row['id']}" if row else None

    def _find(self, c, key: str):
        if key.startswith("name:"):
            return c.execute("SELECT id FROM playlists WHERE source_url IS NULL AND lower(name)=?", (key[5:],)).fetchone()
        return c.execute("SELECT id FROM playlists WHERE source_url=?", (key,)).fetchone()

    def apply(self, c, data, env, device):
        key = self.key(data["title"], data.get("source_url"))
        row = self._find(c, key)
        if row:
            pid = row["id"]
            c.execute("UPDATE playlists SET name=? WHERE id=?", (data["title"], pid))
        else:
            pid = c.execute("INSERT INTO playlists(name,source_url) VALUES(?,?)", (data["title"], data.get("source_url"))).lastrowid
        c.execute("DELETE FROM playlist_items WHERE playlist_id=?", (pid,))
        pos = 0
        for it in data["items"]:
            v = _video(c, yt_of(it["video_ref"]) or "")
            if v is not None and not v["no_sync"]:
                c.execute("INSERT OR IGNORE INTO playlist_items(playlist_id,video_id,position) VALUES(?,?,?)", (pid, v["id"], pos))
                pos += 1
        return True

    def remove(self, c, key, scope, env, device):
        row = self._find(c, key)
        if row:
            c.execute("DELETE FROM playlists WHERE id=?", (row["id"],))


class SyncOffsets(VideoMapper):
    name, model = "sync_offsets", OffsetData

    def key_of(self, c, data, device):
        return data["lang"]

    def rows(self, c, v, env):
        return {r["lang"]: {"video_ref": video_ref(v["youtube_id"]), "lang": r["lang"], "offset_ms": r["offset_ms"]}
                for r in c.execute("SELECT lang, offset_ms FROM sub_offsets WHERE video_id=?", (v["id"],))}

    def write(self, c, v, data, env):
        if data["lang"] not in LANGS:
            return
        if data["offset_ms"] == 0:
            c.execute("DELETE FROM sub_offsets WHERE video_id=? AND lang=?", (v["id"], data["lang"]))
        else:
            c.execute("INSERT INTO sub_offsets(video_id,lang,offset_ms) VALUES(?,?,?) ON CONFLICT(video_id,lang) DO UPDATE SET offset_ms=excluded.offset_ms",
                      (v["id"], data["lang"], data["offset_ms"]))

    def delete(self, c, v, key):
        c.execute("DELETE FROM sub_offsets WHERE video_id=? AND lang=?", (v["id"], key))


class SelectedForks(VideoMapper):
    name, model = "selected_forks", ForkData

    def key_of(self, c, data, device):
        return data["track"].split(":", 1)[1]

    def rows(self, c, v, env):
        return {r["lang"]: {"video_ref": video_ref(v["youtube_id"]), "track": f"subtitle:{r['lang']}", "revision_id": r["revision_id"], "track_id": r["track_id"]}
                for r in c.execute("SELECT lang, revision_id, track_id FROM hub_forks WHERE video_id=?", (v["id"],))}

    def write(self, c, v, data, env):
        lang = data["track"].split(":", 1)[1]
        if lang in LANGS:
            c.execute("INSERT INTO hub_forks(video_id,lang,track_id,revision_id) VALUES(?,?,?,?) ON CONFLICT(video_id,lang) DO UPDATE SET "
                      "track_id=excluded.track_id, revision_id=excluded.revision_id", (v["id"], lang, data["track_id"], data["revision_id"]))

    def delete(self, c, v, key):
        c.execute("DELETE FROM hub_forks WHERE video_id=? AND lang=?", (v["id"], key))


class GlossaryEdits(VideoMapper):
    """Terms of a glossary the user edited (an automatic, unedited glossary is not synced)."""
    name, model = "glossary_edits", GlossData

    def key_of(self, c, data, device):
        return data["term"].casefold()

    @staticmethod
    def _terms(c, vid: int) -> tuple[list[dict], bool]:
        r = c.execute("SELECT terms, edited FROM glossaries WHERE video_id=?", (vid,)).fetchone()
        if r is None:
            return [], False
        try:
            terms = json.loads(r["terms"])
        except ValueError:
            terms = []
        return [t for t in terms if isinstance(t, dict) and isinstance(t.get("en"), str)], bool(r["edited"])

    def rows(self, c, v, env):
        terms, edited = self._terms(c, v["id"])
        if not edited:
            return {}
        return {t["en"].casefold(): {"video_ref": video_ref(v["youtube_id"]), "term": t["en"][:80], "translation": str(t.get("fa") or "")[:80],
                                     "keep": bool(t.get("keep"))} for t in terms}

    def _save(self, c, vid: int, terms: list[dict]) -> None:
        c.execute("INSERT INTO glossaries(video_id,transcript_hash,terms,edited) VALUES(?,?,?,1) ON CONFLICT(video_id) DO UPDATE SET terms=excluded.terms, edited=1",
                  (vid, "", json.dumps(terms, ensure_ascii=False)))

    def write(self, c, v, data, env):
        terms, _ = self._terms(c, v["id"])
        term = {"en": data["term"], "fa": "" if data["keep"] else (data.get("translation") or ""), "keep": data["keep"]}
        if not term["fa"] and not term["keep"]:
            return
        terms = [t for t in terms if t["en"].casefold() != data["term"].casefold()] + [term]
        self._save(c, v["id"], terms[:60])

    def delete(self, c, v, key):
        terms, edited = self._terms(c, v["id"])
        if edited:
            self._save(c, v["id"], [t for t in terms if t["en"].casefold() != key])


class Subscriptions(Mapper):
    name, model = "subscriptions", SubData

    def key_of(self, c, data, device):
        return data["url"]

    def scopes(self, c, env):
        return [str(r["id"]) for r in c.execute("SELECT id FROM subscriptions")]

    def snapshot(self, c, scope, env):
        r = c.execute("SELECT * FROM subscriptions WHERE id=?", (scope,)).fetchone()
        if r is None or len(r["url"]) > 600:
            return {}
        return {r["url"]: {"kind": r["kind"], "url": r["url"], "title": r["title"][:300], "max_height": r["max_height"],
                           "auto_subs": bool(r["auto_subs"]), "translate": bool(r["translate"]), "paused": bool(r["paused"])}}

    def scope_of(self, c, data):
        row = c.execute("SELECT id FROM subscriptions WHERE url=?", (data.get("url"),)).fetchone()
        return str(row["id"]) if row else None

    def apply(self, c, data, env, device):
        from ..subscriptions import validate_feed_url  # only followable YouTube channels or playlists, like the add-subscription form
        try:
            url = validate_feed_url(data["url"])
        except Invalid:
            return True
        vals = (data.get("title") or "", data["kind"], data["max_height"], int(data["auto_subs"]), int(data["translate"]), int(data["paused"]))
        if c.execute("SELECT 1 FROM subscriptions WHERE url=?", (url,)).fetchone():
            c.execute("UPDATE subscriptions SET title=?, kind=?, max_height=?, auto_subs=?, translate=?, paused=? WHERE url=?", (*vals, url))
        else:  # no backfill: a synced subscription must not start downloading the newest videos by itself
            c.execute("INSERT INTO subscriptions(title,kind,max_height,auto_subs,translate,paused,url,initial_backfill) VALUES(?,?,?,?,?,?,?,0)", (*vals, url))
        return True

    def remove(self, c, key, scope, env, device):
        c.execute("DELETE FROM subscriptions WHERE url=?", (key,))


class Settings(Mapper):
    name, model = "settings", SettingData

    def key_of(self, c, data, device):
        return data["key"]

    def scopes(self, c, env):
        """Only settings the user changed: a fresh computer must not push its defaults over another computer's choices."""
        from ..settings import Settings as Defaults
        default, current = Defaults().model_dump(mode="json"), env.settings.get().model_dump(mode="json")
        return [k for k in SYNCED_SETTINGS if current[k] != default[k]]

    def snapshot(self, c, scope, env):
        if scope not in SYNCED_SETTINGS:
            return {}
        return {scope: {"key": scope, "value": env.settings.get().model_dump(mode="json")[scope]}}

    def scope_of(self, c, data):
        return data.get("key") if data.get("key") in SYNCED_SETTINGS else None

    def apply(self, c, data, env, device):
        if data["key"] in SYNCED_SETTINGS:  # a key outside the allowlist (a hostile or newer client) is ignored
            try:
                env.settings.update({data["key"]: data["value"]}, notify=False)
            except (ValueError, TypeError):
                pass
        return True


class LibVideo(Mapper):
    """The private library list entry of a YouTube video (PUT /me/library/videos/{id}); received changes are handled by the library stage."""
    name = "lib_video"

    def scopes(self, c, env):
        return [r["youtube_id"] for r in c.execute("SELECT DISTINCT v.youtube_id FROM videos v JOIN subtitles s ON s.video_id=v.id WHERE v.youtube_id IS NOT NULL")]

    def snapshot(self, c, scope, env):
        v = _video(c, scope)
        if v is None:
            return None
        langs = [r["lang"] for r in c.execute(
            f"SELECT lang FROM subtitles WHERE video_id=? AND lang IN ('en','fa') AND kind IN ({','.join('?' * len(LIB_KINDS))}) ORDER BY lang", (v["id"], *LIB_KINDS))]
        if v["no_sync"] or not langs:
            return {}
        d: dict[str, Any] = {"title": v["title"][:300], "languages": langs, "active": {lang: "main" for lang in langs},
                             "thumbnail_url": f"https://i.ytimg.com/vi/{scope}/hqdefault.jpg", "position_s": round(v["position"], 1), "watched": bool(v["watched_at"])}
        if v["channel"]:
            d["channel"] = v["channel"][:150]
        if v["duration"] > 0:
            d["duration_s"] = int(v["duration"])
        return {scope: d}


class LibTrack(Mapper):
    """One subtitle track of a YouTube video, sent as WebVTT with how it was made (PUT /me/library/videos/{id}/tracks/{lang}/main)."""
    name = "lib_track"

    def scopes(self, c, env):
        return [f"{r['youtube_id']}|{r['lang']}" for r in c.execute(
            "SELECT v.youtube_id, s.lang FROM subtitles s JOIN videos v ON v.id=s.video_id WHERE v.youtube_id IS NOT NULL AND s.lang IN ('en','fa')")]

    def snapshot(self, c, scope, env):
        yt, _, lang = scope.partition("|")
        v = _video(c, yt)
        if v is None:
            return None
        s = c.execute("SELECT kind, provider FROM subtitles WHERE video_id=? AND lang=?", (v["id"], lang)).fetchone()
        if v["no_sync"] or s is None or s["kind"] not in LIB_KINDS or lang not in LIB_LANGS:
            return {}
        content = env.read_track(v["id"], lang)
        if not content or len(content.encode("utf-8")) > MAX_TRACK_BYTES:
            return {}
        return {scope: {"content": content, "meta": track_meta(c, v["id"], lang, s["kind"], s["provider"])}}


def track_meta(c: sqlite3.Connection, video_id: int, lang: str, kind: str, provider: str | None) -> dict[str, Any]:
    """How a track was made (kind, provider, model, mode, cost): small, no secrets, shown by the phone and the community."""
    meta: dict[str, Any] = {"kind": kind, "source": "oly-desktop"}
    if provider:
        meta["provider"] = provider[:60]
    r = c.execute("SELECT info FROM translation_info WHERE video_id=? AND lang=?", (video_id, lang)).fetchone()
    if r:
        try:
            info = json.loads(r["info"])
        except ValueError:
            info = {}
        for k, limit in (("model", 120), ("mode", 60), ("provider", 60)):
            if isinstance(info.get(k), str) and info[k]:
                meta[k] = info[k][:limit]
        if isinstance(info.get("cost"), (int, float)):
            meta["cost"] = float(info["cost"])
    return meta


MAPPERS: dict[str, Mapper] = {m.name: m for m in (Vocabulary(), KnownWords(), ReviewLog(), Bookmarks(), Positions(), WatchTime(), Playlists(), SyncOffsets(),
                                                  SelectedForks(), GlossaryEdits(), Subscriptions(), Settings(), LibVideo(), LibTrack())}
SYNC_COLLECTIONS = tuple(n for n in MAPPERS if not n.startswith("lib_"))  # sent with POST /sync/push
LIB_COLLECTIONS = ("lib_video", "lib_track")  # sent with PUT /me/library/...
