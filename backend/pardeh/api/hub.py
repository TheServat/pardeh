"""HTTP layer of the Hub client (/api/hub/*): account, sync status and community subtitles. Validation and delegation only.

Every route is loopback-only: the account, its token flow and the sync are this computer's owner's business, so a device on the
LAN gets 403 `local_only`. The token is never part of any response.
"""
from __future__ import annotations

import webbrowser
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..services.hub.errors import HubError, HubUnavailable
from ..services.hub.service import HubService
from .guard import local_only


class ApplyBody(BaseModel):
    lang: Literal["fa", "en"]
    revision_id: int | None = None


def build_router(hub: HubService, desktop: bool) -> APIRouter:
    r = APIRouter(prefix="/api/hub", dependencies=[Depends(local_only)])

    def fail(e: HubError) -> JSONResponse:
        return JSONResponse({"detail": e.code}, status_code=503 if isinstance(e, HubUnavailable) else 502)

    @r.get("/status")
    def status():
        return hub.status()

    @r.post("/signin", status_code=202)
    def signin():
        try:
            view = hub.auth.start()
        except HubError as e:
            return fail(e)
        _open(hub.auth.page_url())
        return view

    def _open(url: str | None) -> None:
        if desktop and url:  # the desktop webview does not open new windows itself; a browser tab does it in development
            webbrowser.open(url, new=2)

    @r.post("/signin/open", status_code=204)
    def signin_open() -> None:
        _open(hub.auth.page_url())

    @r.delete("/signin", status_code=204)
    def signin_cancel() -> None:
        hub.auth.cancel()

    @r.post("/signout", status_code=204)
    def signout() -> None:
        hub.sign_out()

    @r.post("/sync", status_code=202)
    def sync_now():
        hub.request_sync()
        return {"queued": True}

    @r.get("/community/{video_id}")
    def community(video_id: int):
        return hub.community.listing(video_id)

    @r.post("/community/{video_id}/apply")
    def community_apply(video_id: int, body: ApplyBody):
        try:
            return hub.community.apply(video_id, body.lang, body.revision_id)
        except HubError as e:
            return fail(e)

    return r
