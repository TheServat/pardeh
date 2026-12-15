"""An in-process fake of the Pisheyar Hub API (httpx.MockTransport) with the real protocol rules: last-writer-wins by (hlc, device),
tombstones, append-only review_log, idempotency keys, cursors, private library, community content and failure injection."""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import threading
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

import httpx

COLLECTIONS = {"vocabulary", "known_words", "review_log", "bookmarks", "notes", "positions", "watch_time", "playlists", "sync_offsets",
               "selected_forks", "glossary_edits", "subscriptions", "settings"}
ZERO = "000000000000000.00000"
SECRETISH = ("api_key", "apikey", "secret", "cookie", "token", "password", "authorization")


class FakeHub:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.valid_tokens = {"tok-1": {"id": 7, "name": "Sajjad", "email": "s@example.com", "role": "user"}}
        self.issue_token = "tok-1"
        self.pending_polls = 1  # device/token answers 202 this many times, then 200
        self.denied = False
        self.records: dict[tuple[str, str], dict[str, Any]] = {}
        self.seq = 0
        self.idem: dict[str, tuple[int, bytes]] = {}
        self.calls: list[tuple[str, str, str, str]] = []  # method, host, path, authorization
        self.down_hosts: set[str] = set()
        self.fail_next = 0  # answer the next N API calls with 503
        self.lose_response_next = 0  # apply the next N pushes but "lose" the answer (timeout)
        self.full_resync = False
        self.on_request: Callable[[httpx.Request], None] | None = None
        self.library: dict[str, dict[str, Any]] = {}
        self.lib_seq = 0
        self.uploads: list[dict[str, Any]] = []
        self.community: dict[str, dict[str, Any]] = {}  # yt -> {"video": id, "tracks": {lang: {"id", "revisions": [...], "content": {rev: vtt}}}}
        self.selections: list[tuple[int, int]] = []
        self.rejected_uploads = False

    # ---- plumbing ------------------------------------------------------------------
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, req: httpx.Request) -> httpx.Response:
        host, path = req.url.host, req.url.path
        with self.lock:
            self.calls.append((req.method, host, path, req.headers.get("authorization", "")))
        if self.on_request:
            self.on_request(req)
        if host in self.down_hosts:
            raise httpx.ConnectError("down", request=req)
        with self.lock:
            if self.fail_next > 0 and path.startswith("/api/") and not path.endswith("/device/token"):
                self.fail_next -= 1
                return httpx.Response(503, json={"title": "unavailable", "status": 503})
            return self._route(req, host, path)

    def _json(self, req: httpx.Request) -> dict[str, Any]:
        raw = req.content
        if req.headers.get("content-encoding") == "gzip":
            raw = gzip.decompress(raw)
        return json.loads(raw) if raw else {}

    def _problem(self, status: int, error: str = "", detail: str = "") -> httpx.Response:
        return httpx.Response(status, json={"title": "error", "status": status, "error": error, "detail": detail}, headers={"content-type": "application/problem+json"})

    def _user(self, req: httpx.Request) -> dict[str, Any] | None:
        token = req.headers.get("authorization", "").removeprefix("Bearer ")
        return self.valid_tokens.get(token)

    def _route(self, req: httpx.Request, host: str, path: str) -> httpx.Response:
        m = req.method
        q = {k: v[0] for k, v in parse_qs(req.url.query.decode()).items()}
        if path == "/api/v1/device/code" and m == "POST":
            return httpx.Response(201, json={"device_code": "d" * 48, "user_code": "BCDF-2345", "expires_in": 900, "interval": 1,
                                             "verification_uri": "https://pisheyar.com/device"})
        if path == "/api/v1/device/token" and m == "POST":
            if self.denied:
                return self._problem(400, "access_denied")
            if self.pending_polls > 0:
                self.pending_polls -= 1
                return httpx.Response(202, json={"error": "authorization_pending"})
            return httpx.Response(200, json={"access_token": self.issue_token, "token_type": "Bearer", "device_id": 3})
        if path == "/api/v1/lookup" and m == "POST":
            urls = self._json(req).get("urls", [])
            yt = urls[0].split("v=")[-1] if urls else ""
            c = self.community.get(yt)
            return httpx.Response(200, json={"matches": [{"video": {"id": c["video"]}, "confidence": 0.98, "via": "url", "shift_s": 0}] if c else []})
        mv = re.fullmatch(r"/api/v1/videos/(\d+)", path)
        if mv and m == "GET":
            c = next(x for x in self.community.values() if x["video"] == int(mv.group(1)))
            return httpx.Response(200, json={"id": c["video"], "tracks": [{"id": t["id"], "kind": "subtitle", "language": lang, "default_revision_id": t["revisions"][0]["id"]}
                                                                           for lang, t in c["tracks"].items()]})
        mt = re.fullmatch(r"/api/v1/tracks/(\d+)", path)
        if mt and m == "GET":
            for c in self.community.values():
                for lang, t in c["tracks"].items():
                    if t["id"] == int(mt.group(1)):
                        return httpx.Response(200, json={"id": t["id"], "language": lang, "revisions": t["revisions"]})
        mc = re.fullmatch(r"/api/v1/tracks/(\d+)/content", path)
        if mc and m == "GET":
            for c in self.community.values():
                for t in c["tracks"].values():
                    if t["id"] == int(mc.group(1)):
                        return httpx.Response(200, text=t["content"][int(q["revision"])], headers={"content-type": "text/vtt"})
        if re.fullmatch(r"/api/v1/tracks/\d+/selection", path) and m == "PUT":
            self.selections.append((int(path.split("/")[4]), self._json(req)["revision_id"]))
            return httpx.Response(200, json={})
        user = self._user(req)
        if user is None:
            return self._problem(401)
        if path == "/api/v1/me":
            return httpx.Response(200, json=user)
        if path == "/api/v1/me/logout" and m == "POST":
            self.valid_tokens.pop(req.headers["authorization"].removeprefix("Bearer "), None)
            return httpx.Response(204)
        if path == "/api/v1/sync/push" and m == "POST":
            return self._push(req)
        if path == "/api/v1/sync/pull":
            return self._pull(q)
        if path == "/api/v1/sync/status":
            return httpx.Response(200, json={"cursor": self.seq, "bytes": 100, "quota_bytes": 50 * 1024 * 1024, "compacted_seq": 0})
        if path == "/api/v1/uploads" and m == "POST":
            body = self._json(req)
            if body.get("private") or self.rejected_uploads:
                return self._problem(422 if body.get("private") else 403)
            key = req.headers.get("idempotency-key", "")
            if key in self.idem:
                return httpx.Response(self.idem[key][0], content=self.idem[key][1])
            self.uploads.append(body)
            out = json.dumps({"video": {"id": 1}, "track_id": 9, "created": True, "revision": {"id": 100 + len(self.uploads), "is_default": True}}).encode()
            self.idem[key] = (201, out)
            return httpx.Response(201, content=out)
        return self._library(req, m, path, q)

    # ---- sync ------------------------------------------------------------------------
    def _push(self, req: httpx.Request) -> httpx.Response:
        key = req.headers.get("idempotency-key", "")
        if key in self.idem:
            return httpx.Response(self.idem[key][0], content=self.idem[key][1])
        body = self._json(req)
        accepted, rejected = [], []
        for ch in body["changes"]:
            col, rid, hlc, dev = ch["collection"], ch["record_id"], ch["hlc"], body["device_id"]
            if col not in COLLECTIONS:
                rejected.append({"collection": col, "record_id": rid, "reason": "unknown_collection"})
                continue
            data = ch.get("data")
            if data is not None and any(s in k.lower() for k in data for s in SECRETISH):
                rejected.append({"collection": col, "record_id": rid, "reason": "invalid"})
                continue
            cur = self.records.get((col, rid))
            if cur and (col == "review_log" or (cur["hlc"], cur["device"]) == (hlc, dev)):
                accepted.append({"collection": col, "record_id": rid, "server_seq": cur["seq"], "duplicate": True})
                continue
            if cur and not ((hlc, dev) > (cur["hlc"], cur["device"])):
                rejected.append({"collection": col, "record_id": rid, "reason": "stale"})
                continue
            self.seq += 1
            self.records[(col, rid)] = {"hlc": hlc, "device": dev, "deleted": bool(ch.get("deleted")), "data": data, "seq": self.seq}
            accepted.append({"collection": col, "record_id": rid, "server_seq": self.seq})
        out = json.dumps({"accepted": accepted, "rejected": rejected, "cursor": self.seq}).encode()
        self.idem[key] = (200, out)
        if self.lose_response_next > 0:
            self.lose_response_next -= 1
            raise httpx.ReadTimeout("lost", request=req)
        return httpx.Response(200, content=out)

    def _pull(self, q: dict[str, str]) -> httpx.Response:
        if self.full_resync:
            self.full_resync = False
            return httpx.Response(200, json={"changes": [], "cursor": int(q.get("since", 0)), "has_more": False, "full_resync_required": True})
        since, limit = int(q.get("since", 0)), int(q.get("limit", 200))
        rows = sorted(((k, v) for k, v in self.records.items() if v["seq"] > since), key=lambda kv: kv[1]["seq"])
        page = rows[:limit]
        changes = [{"collection": k[0], "record_id": k[1], "deleted": v["deleted"], "hlc": v["hlc"], "device_id": v["device"], "server_seq": v["seq"], "data": v["data"]} for k, v in page]
        return httpx.Response(200, json={"changes": changes, "cursor": page[-1][1]["seq"] if page else since, "has_more": len(rows) > limit, "full_resync_required": False})

    # ---- private library ----------------------------------------------------------------
    def _library(self, req: httpx.Request, m: str, path: str, q: dict[str, str]) -> httpx.Response:
        if path == "/api/v1/me/library" and m == "GET":
            since = int(q.get("since", 0))
            items = sorted((v for v in self.library.values() if v["server_seq"] > since), key=lambda v: v["server_seq"])
            out = [{"yt_id": v["yt_id"], "server_seq": v["server_seq"], "hlc": v["hlc"], "device_id": v["device"], "deleted": v["deleted"], "video": v["video"],
                    "tracks": [{"lang": t["lang"], "track_id": "main", "hlc": t["hlc"], "device_id": t["device"], "deleted": t["deleted"], "size": len(t["content"] or ""), "meta": t["meta"]}
                               for t in v["tracks"].values()]} for v in items]
            return httpx.Response(200, json={"items": out, "cursor": items[-1]["server_seq"] if items else since, "has_more": False, "full_resync_required": False})
        mt = re.fullmatch(r"/api/v1/me/library/videos/([^/]+)/tracks/([^/]+)/main", path)
        if mt and m == "GET":
            t = self.library.get(mt.group(1), {}).get("tracks", {}).get(mt.group(2))
            return httpx.Response(200, text=t["content"], headers={"content-type": "text/vtt"}) if t and not t["deleted"] else self._problem(404)
        body = self._json(req) if m == "PUT" else {}
        if mt and m == "PUT":
            v = self._lib_video(mt.group(1))
            t = v["tracks"].get(mt.group(2))
            hlc, dev = body["hlc"], body["device_id"]
            if t and (t["hlc"], t["device"]) == (hlc, dev):
                return httpx.Response(200, json={"result": "duplicate", "server_seq": v["server_seq"], "hlc": hlc, "device_id": dev, "size": 0})
            if t and not (hlc, dev) > (t["hlc"], t["device"]):
                return httpx.Response(200, json={"result": "stale", "server_seq": v["server_seq"], "hlc": t["hlc"], "device_id": t["device"], "size": 0})
            self.lib_seq += 1
            v["tracks"][mt.group(2)] = {"lang": mt.group(2), "hlc": hlc, "device": dev, "deleted": bool(body.get("deleted")), "content": body.get("content"), "meta": body.get("meta")}
            v["server_seq"] = self.lib_seq
            return httpx.Response(200, json={"result": "accepted", "server_seq": self.lib_seq, "hlc": hlc, "device_id": dev, "size": len(body.get("content") or "")})
        mv = re.fullmatch(r"/api/v1/me/library/videos/([^/]+)", path)
        if mv and m == "PUT":
            v = self._lib_video(mv.group(1))
            hlc, dev = body["hlc"], body["device_id"]
            if v["hlc"] != ZERO and not (hlc, dev) > (v["hlc"], v["device"]) and (hlc, dev) != (v["hlc"], v["device"]):
                return httpx.Response(200, json={"result": "stale", "server_seq": v["server_seq"], "hlc": v["hlc"], "device_id": v["device"]})
            self.lib_seq += 1
            v.update(hlc=hlc, device=dev, deleted=bool(body.get("deleted")), video=body.get("video"), server_seq=self.lib_seq)
            return httpx.Response(200, json={"result": "accepted", "server_seq": self.lib_seq, "hlc": hlc, "device_id": dev})
        return self._problem(404)

    def _lib_video(self, yt: str) -> dict[str, Any]:
        return self.library.setdefault(yt, {"yt_id": yt, "hlc": ZERO, "device": "", "deleted": False, "video": None, "tracks": {}, "server_seq": 0})


def idem_key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:40]
