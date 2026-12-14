"""FastAPI application factory (HTTP layer only: validation + delegation)."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import shutil
import sys
import tempfile
import time
import webbrowser
from urllib.parse import urlparse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, AsyncIterator, Callable

import httpx
from fastapi import APIRouter, FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..adapters.db import Database
from ..adapters.stt import SttEngine
from ..adapters.translators import Translator
from ..adapters.ytdlp import Downloader, YtDlpDownloader
from .. import brand
from ..config import AppConfig, load_config
from ..domain.errors import Invalid, NeedsCookies, NotFound, PardehError
from ..domain.subtitles import Cue
from .learning import learning_router
from .translate_api import translate_router
from . import discover as discover_api, lan as lan_api, stats as stats_api
from ..services.discover import DiscoverServices
from ..services.lan import COOKIE as LAN_COOKIE, is_loopback
from ..version import __version__
from ..services.cookies import MAX_BYTES, CookieStore, TooManyAttempts
from ..services.jobs import EventBus, JobQueue
from ..services.library import LANGS, VIDEO_EXTS, Library
from ..services.pipelines import Pipelines
from ..services.rescan import rescan
from ..services.stats import Stats
from ..services.settings import SECRET_KEYS, SettingsStore

LAUNCH_COOKIE = "pardeh_launch"
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1", "testserver"}


def _under_tmp(path) -> bool:
    import os
    norm = lambda p: os.path.normcase(os.path.realpath(p))
    return norm(path).startswith(norm(tempfile.gettempdir()))


class Services:
    def __init__(self, cfg: AppConfig, dl: Downloader, stt_factory, translator_factory) -> None:
        self.cfg = cfg
        self.settings = SettingsStore(cfg)
        self.db = Database(cfg.db_path)
        self.cookies = CookieStore(cfg)
        self.lib = Library(self.db, self.settings)
        self.bus = EventBus()
        self.queue = JobQueue(self.db, self.bus, lambda: {"net": self.settings.get().max_concurrent_downloads, "gpu": 1, "media": 1})
        self.dl = dl
        self.pipes = Pipelines(cfg, self.lib, self.settings, self.queue, dl, self.cookies, stt_factory, translator_factory)
        self.discover = DiscoverServices(cfg, self.db, self.lib, self.settings, self.queue, self.pipes, dl, self.cookies)


class VideoPatch(BaseModel):
    title: str | None = Field(None, max_length=300)
    categories: list[str] | None = Field(None, max_length=30)
    tags: list[str] | None = Field(None, max_length=50)


class UrlBody(BaseModel):
    url: str = Field(max_length=2048)


class ImportBody(BaseModel):
    path: str = Field(max_length=1024)
    title: str | None = Field(None, max_length=300)
    copy_file: bool = False


class PositionBody(BaseModel):
    position: float = Field(ge=0, le=1e7)


class WatchedBody(BaseModel):
    watched: bool


class PlaylistBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    video_ids: list[int] = []


class PlaylistItemBody(BaseModel):
    video_id: int


class OrderBody(BaseModel):
    video_ids: list[int]


class CueModel(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str = Field(max_length=2000)


class CookiesBody(BaseModel):
    text: str = Field(max_length=MAX_BYTES)


class SecretBody(BaseModel):
    key: str
    value: str = Field(max_length=500)


def create_app(cfg: AppConfig | None = None, downloader: Downloader | None = None,
               stt_factory: Callable[[], SttEngine] | None = None,
               translator_factory: Callable[[], Translator] | None = None,
               start_queue: bool = True) -> FastAPI:
    cfg = cfg or load_config()
    if "pytest" in sys.modules and not _under_tmp(cfg.data_dir):
        raise RuntimeError(f"Tests must use a temporary data dir, got {cfg.data_dir}")  # never touch real user data
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs must never reach the logs
    svc = Services(cfg, downloader or YtDlpDownloader(), stt_factory, translator_factory)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if start_queue:
            svc.queue.start()
            svc.discover.start()
        yield
        svc.discover.stop()
        svc.queue.stop()

    app = FastAPI(title=brand.NAME, version=__version__, lifespan=lifespan)
    app.state.svc = svc

    launch_token = cfg.launch_token

    def _token_ok(candidate: str | None) -> bool:
        return bool(candidate) and hmac.compare_digest(candidate.encode(), launch_token.encode())

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = request.url.hostname
        lan = svc.discover.lan
        client = request.client.host if request.client else None
        if launch_token and is_loopback(client):
            # Desktop shell: another program on this PC must not use the API just because it is loopback. The shell opens
            # /__launch?t=<token> once, which sets an HttpOnly cookie; everything else needs that cookie (or the header).
            path = request.url.path
            if path == "/__launch" and _token_ok(request.query_params.get("t")):
                resp = RedirectResponse("/", status_code=303)
                resp.set_cookie(LAUNCH_COOKIE, launch_token, httponly=True, samesite="strict", path="/")
                return resp
            exempt = path == "/api/health" or (path == "/api/cookies" and request.method == "POST")  # extension checks its own token
            if not exempt and not (_token_ok(request.cookies.get(LAUNCH_COOKIE)) or _token_ok(request.headers.get("x-pardeh-token"))):
                return JSONResponse({"detail": "launch_token_required"}, status_code=401)
        if (denied := lan.deny(request.method, request.url.path, client, request.cookies.get(LAN_COOKIE))):
            return JSONResponse({"detail": denied[1]}, status_code=denied[0])  # non-loopback needs the LAN setting and token cookie
        if not lan.host_allowed(host, client):  # DNS-rebinding protection (LAN clients may use an IP or this machine's name)
            return JSONResponse({"detail": "Bad host"}, status_code=400)
        origin = request.headers.get("origin")
        if request.url.path == "/api/cookies" and request.method == "POST":
            return await call_next(request)  # extension endpoint: origin + token checked in the handler
        if origin and request.method not in ("GET", "HEAD", "OPTIONS"):
            oh = urlparse(origin).hostname
            if oh not in ALLOWED_HOSTS and not lan.origin_allowed(oh, host):  # cross-site request forgery
                return JSONResponse({"detail": "Bad origin"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(PardehError)
    async def _domain_error(_: Request, e: PardehError):
        return JSONResponse({"detail": str(e)}, status_code=e.status)

    api = APIRouter(prefix="/api")
    lib, pipes, queue, settings = svc.lib, svc.pipes, svc.queue, svc.settings

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    if launch_token:
        @api.post("/desktop/shutdown", status_code=202)
        def desktop_shutdown() -> dict[str, str]:
            """Graceful stop requested by the desktop shell (only exists in desktop mode; the guard already demands the token)."""
            if (stop := getattr(app.state, "request_exit", None)):
                stop()
            return {"status": "stopping"}

    # ---- videos ----------------------------------------------------------
    @api.get("/videos")
    def list_videos(q: str = Query("", max_length=200), category: str = "", tag: str = "",
                    playlist_id: int | None = None, limit: int = 200, offset: int = 0):
        return lib.list_videos(q, category, tag, playlist_id, limit, offset)

    @api.get("/videos/{video_id}")
    def get_video(video_id: int):
        return lib.get_video(video_id)

    @api.patch("/videos/{video_id}")
    def patch_video(video_id: int, body: VideoPatch):
        return lib.update_video(video_id, body.title, body.categories, body.tags)

    @api.delete("/videos/{video_id}", status_code=204)
    def delete_video(video_id: int):
        lib.delete_video(video_id)

    @api.post("/videos/{video_id}/position", status_code=204)
    def set_position(video_id: int, body: PositionBody):
        lib.set_position(video_id, body.position)

    @api.put("/videos/{video_id}/watched", status_code=204)
    def set_watched(video_id: int, body: WatchedBody):
        lib.set_watched(video_id, body.watched)

    @api.get("/videos/{video_id}/stream")
    def stream(video_id: int):
        row = lib.raw_video(video_id)
        path = lib.abs_path(row["file_path"])
        if row["status"] != "ready" or path is None or not path.is_file():
            raise NotFound("Video file not available")
        return FileResponse(path)  # Starlette serves HTTP Range requests

    @api.get("/videos/{video_id}/thumb")
    def thumb(video_id: int):
        path = lib.abs_path(lib.raw_video(video_id)["thumb_path"])
        if path is None or not path.is_file():
            raise NotFound("No thumbnail")
        return FileResponse(path, headers={"Cache-Control": "max-age=3600"})

    @api.post("/videos/import", status_code=201)
    def import_video(body: ImportBody):
        p = Path(body.path)
        if not p.is_absolute() or ".." in p.parts:
            raise Invalid("Use an absolute path without '..'")
        p = p.resolve(strict=False)
        if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS:
            raise Invalid("Not a supported video file")
        return {"id": pipes.import_file(p, body.title, body.copy_file)}

    @api.post("/videos/upload", status_code=201)
    async def upload_video(file: Annotated[UploadFile, File()]):
        name = Path(file.filename or "video").name  # strip any directory part
        if Path(name).suffix.lower() not in VIDEO_EXTS:
            raise Invalid("Not a supported video file")
        dest = settings.storage_root() / "uploads"
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / name
        n = 1
        while target.exists():
            target = dest / f"{Path(name).stem}-{n}{Path(name).suffix}"
            n += 1
        with target.open("wb") as out:
            shutil.copyfileobj(file.file, out, 1 << 20)
        return {"id": pipes.import_file(target)}

    # ---- subtitles -------------------------------------------------------
    def _lang(lang: str) -> str:
        if lang not in LANGS:
            raise Invalid("Unsupported language")
        return lang

    @api.get("/videos/{video_id}/subtitles/{lang}")
    def get_subtitle(video_id: int, lang: str, format: str = Query("vtt", pattern="^(vtt|srt)$")):
        text = lib.subtitle_text(video_id, _lang(lang), format)
        return PlainTextResponse(text, media_type="text/vtt; charset=utf-8" if format == "vtt" else "application/x-subrip",
                                 headers={"Content-Disposition": f'inline; filename="{video_id}.{lang}.{format}"'})

    @api.put("/videos/{video_id}/subtitles/{lang}", status_code=204)
    def put_subtitle(video_id: int, lang: str, cues: list[CueModel]):
        if not cues or any(c.end <= c.start for c in cues):
            raise Invalid("Cues must be non-empty with end after start")
        info = lib.subtitle_info(video_id, _lang(lang))
        lib.save_subtitle(video_id, lang, "edited" if info else "uploaded", [Cue(c.start, c.end, c.text) for c in cues])

    @api.delete("/videos/{video_id}/subtitles/{lang}", status_code=204)
    def del_subtitle(video_id: int, lang: str):
        lib.delete_subtitle(video_id, _lang(lang))

    @api.post("/videos/{video_id}/subtitles/generate", status_code=202)
    def generate(video_id: int):
        return pipes.submit_transcribe(video_id)

    @api.post("/videos/{video_id}/subtitles/fetch", status_code=202)
    def refetch(video_id: int):
        return pipes.submit_subtitle_fetch(video_id)

    @api.post("/videos/{video_id}/subtitles/translate", status_code=202)
    def translate(video_id: int):
        return pipes.submit_translate(video_id)

    # ---- categories / tags / playlists ----------------------------------
    @api.get("/categories")
    def categories():
        return lib.names("categories")

    @api.get("/tags")
    def tags():
        return lib.names("tags")

    @api.get("/playlists")
    def playlists():
        return lib.list_playlists()

    @api.post("/playlists", status_code=201)
    def create_playlist(body: PlaylistBody):
        pid = lib.create_playlist(body.name)
        if body.video_ids:
            lib.set_playlist_items(pid, body.video_ids)
        return lib.get_playlist(pid)

    @api.get("/playlists/{pid}")
    def get_playlist(pid: int):
        return lib.get_playlist(pid)

    @api.patch("/playlists/{pid}")
    def rename_playlist(pid: int, body: PlaylistBody):
        lib.rename_playlist(pid, body.name)
        return lib.get_playlist(pid)

    @api.delete("/playlists/{pid}", status_code=204)
    def delete_playlist(pid: int):
        lib.delete_playlist(pid)

    @api.post("/playlists/{pid}/items", status_code=201)
    def add_item(pid: int, body: PlaylistItemBody):
        lib.add_to_playlist(pid, body.video_id)
        return lib.get_playlist(pid)

    @api.put("/playlists/{pid}/order")
    def reorder(pid: int, body: OrderBody):
        lib.set_playlist_items(pid, body.video_ids)
        return lib.get_playlist(pid)

    @api.delete("/playlists/{pid}/items/{video_id}", status_code=204)
    def remove_item(pid: int, video_id: int):
        lib.remove_from_playlist(pid, video_id)

    @api.post("/playlists/{pid}/subtitles/translate", status_code=202)
    def translate_playlist(pid: int):
        pl = lib.get_playlist(pid)
        return [pipes.submit_translate(v["id"]) for v in pl["videos"] if v["playable"]]

    @api.post("/playlists/{pid}/subtitles/generate", status_code=202)
    def generate_playlist(pid: int):
        pl = lib.get_playlist(pid)
        return [pipes.submit_transcribe(v["id"]) for v in pl["videos"]
                if v["playable"] and not any(s["lang"] == "en" for s in v["subtitles"])]

    # ---- downloads & jobs -----------------------------------------------
    @api.post("/downloads", status_code=202)
    def download(body: UrlBody):
        return pipes.submit_url(body.url)

    @api.get("/jobs")
    def jobs():
        return queue.list()

    @api.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id: int):
        return queue.cancel(job_id)

    @api.post("/jobs/{job_id}/retry")
    def retry_job(job_id: int):
        return queue.retry(job_id)

    @api.delete("/jobs", status_code=204)
    def clear_jobs():
        queue.clear_finished()

    @api.get("/events")
    async def events(request: Request):
        q = svc.bus.subscribe()

        async def gen() -> AsyncIterator[str]:
            try:
                yield f"data: {json.dumps({'type': 'snapshot', 'jobs': queue.list()})}\n\n"
                while not await request.is_disconnected():
                    try:
                        ev = await asyncio.wait_for(q.get(), 15)
                        yield f"data: {json.dumps(ev)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                svc.bus.unsubscribe(q)

        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    # ---- browser cookies (companion extension) --------------------------
    @api.post("/cookies")
    async def import_cookies(request: Request):
        try:
            ok = svc.cookies.authorize(request.headers.get("origin"), request.headers.get("x-pardeh-token"))
        except TooManyAttempts:
            return JSONResponse({"detail": "Too many attempts"}, status_code=429)
        if not ok:
            return JSONResponse({"detail": "Forbidden"}, status_code=403)
        if int(request.headers.get("content-length") or 0) > MAX_BYTES:
            return JSONResponse({"detail": "Too large"}, status_code=413)
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BYTES:
                return JSONResponse({"detail": "Too large"}, status_code=413)
        return {"count": svc.cookies.save(body.decode("utf-8", errors="replace"))}  # content is never logged or echoed

    @api.post("/cookies/upload")
    def upload_cookies(body: CookiesBody):
        """Manual import from the settings wizard (file contents or pasted text); normal origin guard applies."""
        return {"count": svc.cookies.save(body.text)}

    @api.post("/cookies/test")
    def test_cookies():
        s = settings.get()
        svc.dl.set_cookies(s.cookies_from_browser, s.cookies_file or svc.cookies.path_if_present())
        try:
            svc.dl.probe("https://www.youtube.com/watch?v=dQw4w9WgXcQ", 360)
            return {"ok": True, "code": "ok"}
        except NeedsCookies:
            return {"ok": False, "code": "needs_cookies"}
        except Exception as e:  # network, timeout, extractor errors
            return {"ok": False, "code": "timeout" if "timeout" in str(e) else "error", "detail": str(e)[:200]}

    @api.get("/cookies/status")
    def cookies_status():
        return svc.cookies.status()

    @api.get("/cookies/pairing")
    def cookies_pairing():
        return {"token": svc.cookies.token()}

    @api.post("/cookies/pairing/rotate")
    def cookies_rotate():
        return {"token": svc.cookies.rotate_token()}

    @api.delete("/cookies", status_code=204)
    def cookies_delete():
        svc.cookies.delete()

    # ---- settings & system ----------------------------------------------
    @api.get("/settings")
    def get_settings():
        return {"settings": settings.get().model_dump(), "secrets": settings.masked_secrets(),
                "storage_root": str(settings.storage_root())}

    @api.put("/settings")
    def put_settings(patch: dict[str, Any]):
        try:
            new = settings.update(patch)
        except ValueError as e:
            raise Invalid(str(e)) from e
        settings.storage_root()
        return {"settings": new.model_dump(), "storage_root": str(settings.storage_root())}

    @api.put("/settings/secret", status_code=204)
    def put_secret(body: SecretBody):
        if body.key not in SECRET_KEYS:
            raise Invalid("Unknown secret")
        settings.set_secret(body.key, body.value.strip())

    @api.get("/system")
    def system():
        root = settings.storage_root()
        usage = shutil.disk_usage(root)
        return {"disk_free": usage.free, "disk_total": usage.total, "storage_root": str(root),
                "ytdlp_version": svc.dl.version(), "deno": bool(shutil.which("deno")), "deno_path": shutil.which("deno") or "", "ffmpeg": bool(shutil.which("ffmpeg")), "ffmpeg_path": shutil.which("ffmpeg") or "",
                "version": __version__, "desktop": bool(launch_token), "links": brand.LINKS}

    @api.post("/system/open-link/{key}", status_code=204)
    def open_link(key: str, request: Request) -> None:
        """Open one of the fixed product links in the system browser. The desktop webview does not open new windows itself.
        Desktop mode and the local user only: a LAN device must never make this PC open anything."""
        url = brand.LINKS.get(key)
        if url is None:
            raise NotFound("link")
        if not launch_token or not is_loopback(request.client.host if request.client else None):
            raise Invalid("open_link_desktop_only")
        webbrowser.open(url, new=2)

    @api.post("/library/rescan")
    def library_rescan():
        return rescan(lib)

    @api.post("/translation/test")
    def translation_test():
        """Translate two sample lines with the current provider and report speed plus a recommendation."""
        tr = pipes.translator()
        t0 = time.monotonic()
        try:
            if hasattr(tr, "warm"):
                tr.warm()
            out = tr.translate(["1. Hello, how are you today?", "2. This is a short subtitle test."], [], [], "en", "fa")
        except Exception as e:
            return {"ok": False, "detail": str(e)[:200]}
        secs = round(time.monotonic() - t0, 2)
        tps = round(getattr(tr, "last_tps", 0.0), 1)
        slow = settings.get().translation_provider == "ollama" and (tps and tps < 15 or secs > 20)
        return {"ok": True, "seconds": secs, "tokens_per_second": tps or None, "sample": out[:2],
                "recommendation": "slow" if slow else "ok"}

    @api.get("/system/ollama-models")
    def ollama_models():
        try:
            r = httpx.get(f"{settings.get().ollama_url.rstrip('/')}/api/tags", timeout=5)
            return {"available": True, "models": [m["name"] for m in r.json().get("models", [])]}
        except (httpx.HTTPError, ValueError):
            return {"available": False, "models": []}

    @api.post("/system/update-downloader")
    def update_downloader():
        try:
            return svc.dl.update()
        except RuntimeError as e:
            raise Invalid(str(e)) from e

    app.include_router(discover_api.build_router(svc.discover))  # summaries, chapters, search, subscriptions, models
    app.include_router(lan_api.build_router(svc.discover.lan))  # LAN access token and QR
    app.include_router(stats_api.build_router(Stats(svc.db)))  # statistics page
    app.include_router(translate_router(svc))  # glossary and translation info (api/translate_api.py)
    app.include_router(learning_router(svc))  # language learning, bookmarks, sprites (api/learning.py)
    app.include_router(api)

    if cfg.frontend_dist:
        dist = cfg.frontend_dist
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path == "api" or path.startswith("api/"):  # never let the SPA fallback answer API paths
                return JSONResponse({"detail": "Not found"}, status_code=404)
            f = (dist / path).resolve()
            if path and dist.resolve() in f.parents and f.is_file():
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    return app
