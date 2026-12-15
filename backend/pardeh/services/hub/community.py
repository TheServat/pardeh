"""Community subtitles: look up what others shared for a YouTube video, apply a revision, and share the user's own tracks.

Reading needs no account (public endpoints); sharing needs one and is governed by the "share my subtitles" switch and the
per-video "private" flag. Nothing from the client is used as a URL: the video id comes from our own library and every request
goes to the fixed servers through HubClient.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from typing import Any, Callable

from ...domain.errors import Invalid, NotFound
from ...domain.subtitles import Cue, parse_cues
from ..library import Library
from ..settings import SettingsStore
from .client import HubClient
from .errors import HubError, HubRejected, HubUnavailable
from .mappers import LIB_LANGS, track_meta
from .schemas import CommunityRevision, CommunityTrackDetail, CommunityVideo, LookupResponse, UploadResult
from .store import HubStore

log = logging.getLogger("pardeh.hub.community")
TTL = 300.0  # a listing is reused for five minutes: opening a video twice costs one lookup
CONTENT_MAX = 4 * 1024 * 1024
SHARE_KINDS = ("generated", "translated", "edited", "uploaded")  # the user's own work; community/synced/YouTube tracks are never re-shared
SHARE_PER_RUN = 20
WATCH = "https://www.youtube.com/watch?v="


class Community:
    def __init__(self, client: HubClient, store: HubStore, lib: Library, settings: SettingsStore, reachable: Callable[[], bool],
                 clock: Callable[[], float] = time.time) -> None:
        self.client, self.store, self.lib, self.settings, self._reachable, self._clock = client, store, lib, settings, reachable, clock
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    # ---- read ------------------------------------------------------------------
    def _hub_listing(self, yt: str) -> dict[str, Any] | None:
        """{lang: {"track": id, "revisions": [CommunityRevision...]}} for a video, cached; None when the Hub does not know it."""
        with self._guard:
            lock = self._locks.setdefault(yt, threading.Lock())
        with lock:  # single flight per video: two tabs opening the same video make one set of requests
            hit = self._cache.get(yt)
            if hit and self._clock() - hit[0] < TTL:
                return hit[1] or None
            found = self._fetch(yt)
            self._cache[yt] = (self._clock(), found or {})
            if len(self._cache) > 200:
                self._cache.pop(next(iter(self._cache)))
            return found

    def _fetch(self, yt: str) -> dict[str, Any] | None:
        look = self.client.parse(LookupResponse, self.client.request("POST", "/api/v1/lookup", body={"urls": [WATCH + yt]}, auth=False, retries=2))
        match = max((m for m in look.matches if m.via == "url"), key=lambda m: m.confidence, default=None)
        if match is None:
            return None
        video = self.client.get_model(CommunityVideo, f"/api/v1/videos/{match.video.id}", auth=False)
        out: dict[str, Any] = {}
        for t in video.tracks:
            if t.kind == "subtitle" and t.language in LIB_LANGS and t.language not in out:
                detail = self.client.get_model(CommunityTrackDetail, f"/api/v1/tracks/{t.id}", auth=False)
                out[t.language] = {"track": t.id, "revisions": detail.revisions}
        return out or None

    def listing(self, video_id: int) -> dict[str, Any]:
        v = self.lib.raw_video(video_id)
        yt = v["youtube_id"]
        if not yt:
            return {"available": False, "reason": "no_youtube", "tracks": {}}
        if not self.settings.get().hub_community or v["private"] or v["no_sync"]:
            return {"available": False, "reason": "disabled", "tracks": {}}
        if not self._reachable():
            return {"available": False, "reason": "offline", "tracks": {}}
        try:
            found = self._hub_listing(yt)
        except HubUnavailable:
            return {"available": False, "reason": "offline", "tracks": {}}
        except HubError:
            return {"available": False, "reason": "error", "tracks": {}}
        if not found:
            return {"available": False, "reason": "none", "tracks": {}}
        with self.store.db.connect() as c:
            picked = {r["lang"]: r["revision_id"] for r in c.execute("SELECT lang, revision_id FROM hub_forks WHERE video_id=?", (video_id,))}
            local = {r["lang"] for r in c.execute("SELECT lang FROM subtitles WHERE video_id=?", (video_id,))}
        tracks = {lang: {"revisions": [self._revision(r) for r in info["revisions"]], "selected_revision_id": picked.get(lang), "has_local": lang in local}
                  for lang, info in found.items()}
        return {"available": any(t["revisions"] for t in tracks.values()), "reason": None, "tracks": tracks}

    @staticmethod
    def _revision(r: CommunityRevision) -> dict[str, Any]:
        return {"id": r.id, "parent_id": r.parent_id, "author": r.author.name if r.author else None, "stars_average": r.stars_average,
                "stars_count": r.stars_count, "score": r.score, "is_default": r.is_default, "size": r.size,
                "meta": r.meta.model_dump(exclude_none=True) if r.meta else None, "created_at": r.created_at}

    # ---- apply -------------------------------------------------------------------
    def apply(self, video_id: int, lang: str, revision_id: int | None) -> dict[str, Any]:
        v = self.lib.raw_video(video_id)
        if not v["youtube_id"] or lang not in LIB_LANGS or v["private"] or v["no_sync"]:
            raise Invalid("Community subtitles are not available for this video")
        info = (self._hub_listing(v["youtube_id"]) or {}).get(lang)
        if not info:
            raise NotFound("No community subtitles for this language")
        revisions: list[CommunityRevision] = info["revisions"]
        chosen = next((r for r in revisions if r.id == revision_id), None) if revision_id else next((r for r in revisions if r.is_default), revisions[0] if revisions else None)
        if chosen is None:
            raise NotFound("Revision not found")
        res = self.client.request("GET", f"/api/v1/tracks/{info['track']}/content", query={"revision": chosen.id}, auth=False, max_bytes=CONTENT_MAX)
        cues = parse_cues(res.text())
        if not cues:
            raise Invalid("The community subtitle is empty")
        self.lib.save_subtitle(video_id, lang, "community", cues, provider="community")
        with self.store.db.tx() as c:
            c.execute("INSERT INTO hub_forks(video_id,lang,track_id,revision_id) VALUES(?,?,?,?) ON CONFLICT(video_id,lang) DO UPDATE SET "
                      "track_id=excluded.track_id, revision_id=excluded.revision_id", (video_id, lang, info["track"], chosen.id))
        try:  # remember the pick on the account too (best effort; needs sign-in)
            self.client.request("PUT", f"/api/v1/tracks/{info['track']}/selection", body={"revision_id": chosen.id}, retries=0)
        except HubError:
            pass
        return {"lang": lang, "revision_id": chosen.id}

    # ---- share -----------------------------------------------------------------------
    def share_pending(self, cancel: threading.Event) -> int:
        """Upload the user's own subtitle tracks that changed. Skipped for every private or do-not-sync video, for tracks that are
        not the user's work, and when the switch is off (marks are then dropped: only future changes are shared, never the past)."""
        enabled = self.settings.get().share_subtitles
        shared = 0
        for row in self.store.share_dirty(SHARE_PER_RUN):
            if cancel.is_set():
                break
            yt, _, lang = row["scope"].partition("|")
            payload = self._payload(yt, lang) if enabled else None
            if payload is not None:
                body, ident, vid, digest = payload
                try:
                    res = self.client.request("POST", "/api/v1/uploads", body=body, headers={"Idempotency-Key": ident}, cancel=cancel)
                    revision = self.client.parse(UploadResult, res).revision.id
                except HubRejected as e:  # refused for good (validation, forbidden): remember so it is not retried forever
                    if e.error == "quota_exceeded":
                        raise
                    log.warning("the Hub refused a shared track (HTTP %s)", e.status)
                    revision = None
                with self.store.db.tx() as c:
                    c.execute("INSERT INTO hub_shared(video_id,lang,digest,revision_id,shared_at) VALUES(?,?,?,?,?) ON CONFLICT(video_id,lang) DO UPDATE SET "
                              "digest=excluded.digest, revision_id=excluded.revision_id, shared_at=excluded.shared_at", (vid, lang, digest, revision, int(self._clock())))
                shared += 1
            self.store.clear_share_dirty(row["scope"], row["changed_ms"])
        return shared

    def _payload(self, yt: str, lang: str) -> tuple[dict[str, Any], str, int, str] | None:
        if lang not in LIB_LANGS:
            return None
        v = self.lib.find_by_youtube_id(yt)
        if v is None or v["private"] or v["no_sync"]:
            return None  # the privacy rule: a private video is never sent (the Hub also refuses `private: true`)
        s = self.lib.subtitle_info(v["id"], lang)
        if s is None or s["kind"] not in SHARE_KINDS:
            return None
        try:
            content = self.lib.subtitle_file(v["id"], lang).read_text("utf-8")
        except OSError:
            return None
        if not parse_cues(content) or len(content.encode("utf-8")) > 3 * 1024 * 1024:
            return None
        digest = hashlib.sha256((lang + "\n" + content).encode("utf-8")).hexdigest()[:32]
        with self.store.db.connect() as c:
            if (r := c.execute("SELECT digest FROM hub_shared WHERE video_id=? AND lang=?", (v["id"], lang)).fetchone()) and r["digest"] == digest:
                return None  # already shared as it is
            meta = track_meta(c, v["id"], lang, s["kind"], s["provider"])
            fork = c.execute("SELECT revision_id FROM hub_forks WHERE video_id=? AND lang=?", (v["id"], lang)).fetchone()
        video = {"title": v["title"][:300], "urls": [WATCH + yt]}
        if v["channel"]:
            video["channel"] = v["channel"][:150]
        if v["duration"] > 0:
            video["duration_s"] = int(v["duration"])
        body: dict[str, Any] = {"video": video, "kind": "subtitle", "language": lang, "content": content, "private": False,
                                "meta": {k: meta[k] for k in ("model", "provider", "mode", "cost") if k in meta}}
        if fork and s["kind"] == "edited":
            body["parent_id"] = fork["revision_id"]  # an edit of a community track is a fork of it
        return body, hashlib.sha256(f"{yt}|{lang}|{digest}".encode()).hexdigest()[:40], v["id"], digest
