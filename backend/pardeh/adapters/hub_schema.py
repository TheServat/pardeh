"""SQL of the Hub client: sync bookkeeping tables and the triggers that record local changes (migration 8).

Change capture lives in the database on purpose: a trigger runs in the same transaction as the user's write, so a crash
between "local write" and "push" can never lose a change. A trigger only marks a *scope* dirty (for example one word,
one YouTube video or one day); the sync engine later re-reads the current local state of that scope and turns the
difference into stamped records (see services/hub/engine.py). Marks coalesce, so a burst of position saves is one row.

`hub_guard.applying` is set to 1 by the engine while it writes data received from the Hub, so remote changes are not
echoed back as local ones; it is reset before the same transaction commits, so no other writer ever sees it set.
"""
from __future__ import annotations

# Collections that live in the private sync store (POST /sync/push) vs. the private library (PUT /me/library/...).
VIDEO_SCOPED = ("bookmarks", "positions", "sync_offsets", "glossary_edits", "selected_forks")

TABLES = """
CREATE TABLE IF NOT EXISTS hub_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS hub_guard (applying INTEGER NOT NULL DEFAULT 0);
INSERT INTO hub_guard(applying) SELECT 0 WHERE NOT EXISTS (SELECT 1 FROM hub_guard);
-- Scopes whose local state changed since the last collection.
CREATE TABLE IF NOT EXISTS hub_dirty (
  collection TEXT NOT NULL, scope TEXT NOT NULL, changed_ms INTEGER NOT NULL, PRIMARY KEY (collection, scope));
-- Stamped changes waiting to be sent. The row keeps its stamp, so a retry sends exactly the same record (idempotent).
CREATE TABLE IF NOT EXISTS hub_outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT, collection TEXT NOT NULL, record_id TEXT NOT NULL, scope TEXT NOT NULL, key TEXT NOT NULL,
  hlc TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0, data TEXT, digest TEXT NOT NULL DEFAULT '', UNIQUE (collection, record_id));
-- The last known version of every record (pushed by this device or received): LWW reference and tombstone source.
CREATE TABLE IF NOT EXISTS hub_meta (
  collection TEXT NOT NULL, record_id TEXT NOT NULL, scope TEXT NOT NULL, key TEXT NOT NULL, hlc TEXT NOT NULL, device_id TEXT NOT NULL,
  deleted INTEGER NOT NULL DEFAULT 0, digest TEXT NOT NULL DEFAULT '',
  applied INTEGER NOT NULL DEFAULT 1,   -- 0: received but not applied yet (its video is not in this library)
  payload TEXT,                         -- kept only while applied = 0
  PRIMARY KEY (collection, record_id));
CREATE INDEX IF NOT EXISTS hub_meta_scope ON hub_meta(collection, scope);
CREATE INDEX IF NOT EXISTS hub_meta_pending ON hub_meta(applied) WHERE applied = 0;
-- Watch seconds other devices recorded per day (summed into the statistics).
CREATE TABLE IF NOT EXISTS hub_remote_watch (
  day TEXT NOT NULL, device_id TEXT NOT NULL, seconds INTEGER NOT NULL, PRIMARY KEY (day, device_id));
-- The community revision a track came from (and was picked) per video and language.
CREATE TABLE IF NOT EXISTS hub_forks (
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE, lang TEXT NOT NULL,
  track_id INTEGER NOT NULL DEFAULT 0, revision_id INTEGER NOT NULL, PRIMARY KEY (video_id, lang));
-- What was already shared with the community (content digest), so an unchanged track is never uploaded twice.
CREATE TABLE IF NOT EXISTS hub_shared (
  video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE, lang TEXT NOT NULL, digest TEXT NOT NULL,
  revision_id INTEGER, shared_at INTEGER NOT NULL, PRIMARY KEY (video_id, lang));
"""

_MS = "CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)"
_OFF = "(SELECT applying FROM hub_guard) = 0"


def _mark(collection: str, scope_select: str) -> str:
    """Statement that marks one scope dirty; `scope_select` is a SELECT returning the scope (no row = nothing to mark)."""
    return (f"INSERT INTO hub_dirty(collection, scope, changed_ms) SELECT '{collection}', s, {_MS} FROM ({scope_select}) WHERE s IS NOT NULL "
            "ON CONFLICT(collection, scope) DO UPDATE SET changed_ms = excluded.changed_ms;")


def _video_scope(ref: str) -> str:
    return f"SELECT youtube_id AS s FROM videos WHERE id = {ref}"


def _trigger(name: str, event: str, table: str, body: str, when: str = "") -> str:
    cond = f"WHEN {_OFF}" + (f" AND ({when})" if when else "")
    return f"CREATE TRIGGER IF NOT EXISTS {name} AFTER {event} ON {table} {cond} BEGIN {body} END;"


def _triggers() -> list[str]:
    t: list[str] = []

    def three(prefix: str, table: str, coll: str, new_scope: str, old_scope: str, of: str = "") -> None:
        t.append(_trigger(f"{prefix}_i", "INSERT", table, _mark(coll, new_scope)))
        t.append(_trigger(f"{prefix}_u", f"UPDATE{of}", table, _mark(coll, new_scope) + _mark(coll, old_scope)))
        t.append(_trigger(f"{prefix}_d", "DELETE", table, _mark(coll, old_scope)))

    def sel(expr: str) -> str:
        return f"SELECT {expr} AS s"

    three("hub_vocab", "vocabulary", "vocabulary", sel("lower(NEW.word)"), sel("lower(OLD.word)"))
    three("hub_known", "known_words", "known_words", sel("NEW.lemma"), sel("OLD.lemma"))
    t.append(_trigger("hub_review_i", "INSERT", "review_log", _mark("review_log", sel("CAST(NEW.id AS TEXT)"))))
    three("hub_bookmark", "bookmarks", "bookmarks", _video_scope("NEW.video_id"), _video_scope("OLD.video_id"))
    three("hub_offset", "sub_offsets", "sync_offsets", _video_scope("NEW.video_id"), _video_scope("OLD.video_id"))
    three("hub_fork", "hub_forks", "selected_forks", _video_scope("NEW.video_id"), _video_scope("OLD.video_id"))
    three("hub_gloss", "glossaries", "glossary_edits", _video_scope("NEW.video_id"), _video_scope("OLD.video_id"))
    three("hub_sub", "subtitles", "lib_track", sel("(SELECT youtube_id FROM videos WHERE id = NEW.video_id) || '|' || NEW.lang"),
          sel("(SELECT youtube_id FROM videos WHERE id = OLD.video_id) || '|' || OLD.lang"))
    for ev, ref in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):  # the library list and community upload follow a track
        body = _mark("lib_video", _video_scope(f"{ref}.video_id")) + _mark("share", sel(f"(SELECT youtube_id FROM videos WHERE id = {ref}.video_id) || '|' || {ref}.lang"))
        t.append(_trigger(f"hub_sub_x{ev[0].lower()}", ev, "subtitles", body))
    # A video changing: progress, title, "do not sync". `position` saves are frequent, hence one coalesced mark per scope.
    t.append(_trigger("hub_video_pos", "UPDATE OF position, watched_at, title, channel, duration", "videos",
                      _mark("positions", sel("NEW.youtube_id")) + _mark("lib_video", sel("NEW.youtube_id"))))
    every = "".join(_mark(c, sel("NEW.youtube_id")) for c in (*VIDEO_SCOPED, "lib_video"))
    every += "".join(_mark("lib_track", sel(f"NEW.youtube_id || '|{lang}'")) for lang in ("en", "fa"))
    t.append(_trigger("hub_video_nosync", "UPDATE OF no_sync", "videos", every, "OLD.no_sync <> NEW.no_sync"))
    t.append(_trigger("hub_video_private", "UPDATE OF private", "videos",
                      "".join(_mark("share", sel(f"NEW.youtube_id || '|{lang}'")) for lang in ("en", "fa")), "OLD.private <> NEW.private"))
    # Deleting a video must not delete its bookmarks etc. on the other devices: keep their records, apply again if the video returns.
    marks = ",".join(f"'{c}'" for c in VIDEO_SCOPED)
    t.append("CREATE TRIGGER IF NOT EXISTS hub_video_gone AFTER DELETE ON videos WHEN OLD.youtube_id IS NOT NULL BEGIN "
             f"UPDATE hub_meta SET applied = 0, payload = NULL WHERE collection IN ({marks}) AND scope = OLD.youtube_id AND deleted = 0; END;")
    three("hub_plist", "playlists", "playlists", sel("'p' || NEW.id"), sel("'p' || OLD.id"))
    for ev, ref in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
        t.append(_trigger(f"hub_pitem_{ev[0].lower()}", ev, "playlist_items",
                          _mark("playlists", f"SELECT 'p' || id AS s FROM playlists WHERE id = {ref}.playlist_id")))
    cols = " OF url, title, kind, max_height, auto_subs, translate, paused"
    three("hub_sub_feed", "subscriptions", "subscriptions", sel("CAST(NEW.id AS TEXT)"), sel("CAST(OLD.id AS TEXT)"), cols)
    # Watch time per day (all videos together; local-file videos count too).
    t.append(_trigger("hub_watch_i", "INSERT", "watch_days", _mark("watch_time", sel("NEW.day"))))
    t.append(_trigger("hub_watch_u", "UPDATE", "watch_days", _mark("watch_time", sel("NEW.day"))))
    return t


def migrate(c) -> None:
    """Migration 8: video privacy flags, Hub bookkeeping tables and the change-capture triggers (idempotent)."""
    cols = {r["name"] for r in c.execute("PRAGMA table_info(videos)")}
    for col in ("private", "no_sync"):
        if col not in cols:
            c.execute(f"ALTER TABLE videos ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0")
    from .db import _statements  # noqa: PLC0415  (avoids a circular import at module load)
    for st in _statements(TABLES):
        c.execute(st)
    for st in _triggers():
        c.execute(st)
