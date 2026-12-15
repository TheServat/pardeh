"""Downloader (yt-dlp) status, check and update. Reading the status is open to the library's devices; everything that
changes or fetches anything is for this computer only."""
from fastapi import APIRouter, Depends

from ..services.ytdlp_update import YtdlpUpdater
from .guard import local_only


def build_router(updater: YtdlpUpdater) -> APIRouter:
    r = APIRouter(prefix="/api/system")
    local = [Depends(local_only)]

    @r.get("/downloader")
    def status():
        return updater.status()

    @r.post("/downloader/check", dependencies=local)
    def check():
        return updater.check()

    @r.post("/update-downloader", dependencies=local)
    def update():
        """Starts the update in the background (a running one is returned instead of a second one); poll GET /system/downloader."""
        return updater.start()

    @r.post("/downloader/revert", dependencies=local)
    def revert():
        return updater.revert()

    return r
