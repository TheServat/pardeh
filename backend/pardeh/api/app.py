"""FastAPI application factory (HTTP layer only: validation + delegation)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import shutil
import sys
import tempfile
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, AsyncIterator, Callable

import httpx
from fastapi import APIRouter, Depends, FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..adapters.db import Database
from ..adapters.stt import SttEngine
from ..adapters.translators import Translator
from ..adapters.ytdlp import Downloader, YtDlpDownloader
from .. import brand, logredact, runtime
from ..mcp.api import build_router as mcp_router
from ..mcp.runtime import McpRuntime
from ..config import AppConfig, load_config
from ..domain.errors import Invalid, NeedsCookies, NotFound, PardehError
from ..domain.subtitles import Cue
from .learning import learning_router
from .translate_api import translate_router
from .guard import SECURITY_HEADERS, OriginPolicy, dev_origins_from_env, local_only
from . import discover as discover_api, hub as hub_api, ytdlp as ytdlp_api, licenses as licenses_api, lan as lan_api, local_models as local_models_api, stats as stats_api
from ..services.discover import DiscoverServices
from ..services.extra_providers import ExtraProviders
from ..services.learning_services import LearningServices
from ..services.lan import COOKIE as LAN_COOKIE, is_loopback
from ..services.hub.service import HubService
from ..services.reachability import SiteReachability
from ..services.ytdlp_update import YtdlpUpdater
from ..version import __version__
from ..services.cookies import MAX_BYTES, CookieStore, TooManyAttempts
from ..services import browserext
from .pairpage import HTML as PAIR_HTML, PAIR_PATH, SCRIPT as PAIR_SCRIPT, SCRIPT_PATH as PAIR_SCRIPT_PATH
from ..services.jobs import EventBus, JobQueue
from ..services.openurl import check_openable
from ..services.library import LANGS, VIDEO_EXTS, Library, create_unique, validate_import_path
from ..services.pipelines import Pipelines
from ..services.folders import LibraryFolders
from ..services.rescan import rescan
from ..services.settings import SECRET_KEYS, SettingsStore

LAUNCH_COOKIE = "pardeh_launch"
EXTENSION_POSTS = frozenset({"/api/cookies", "/api/cookies/redeem"})


def _under_tmp(path) -> bool:
    import os
    norm = lambda p: os.path.normcase(os.path.realpath(p))
    return norm(path).startswith(norm(tempfile.gettempdir()))


class Services:
    def __init__(self, cfg: AppConfig, dl: Downloader, stt_factory, translator_factory, site: SiteReachability,
                 hub_transport: httpx.BaseTransport | None = None) -> None:
        self.cfg = cfg
        self.settings = SettingsStore(cfg)
        self.db = Database(cfg.db_path)
        self.cookies = CookieStore(cfg)
        self.lib = Library(self.db, self.settings)
        self.bus = EventBus()
        self.queue = JobQueue(self.db, self.bus, lambda: {"net": self.settings.get().max_concurrent_downloads, "gpu": 1, "media": 1, "hub": 1})
        self.dl = dl
        self.ytdlp = YtdlpUpdater(dl, cfg.data_dir / "ytdlp", wheel_mode=runtime.is_frozen())  # yt-dlp updates without a Pisheyar release
        self.providers = ExtraProviders()  # plug-in providers (the MCP layer registers "mcp-sampling" and "agent")
        self.pipes = Pipelines(cfg, self.lib, self.settings, self.queue, dl, self.cookies, stt_factory, translator_factory, providers=self.providers)
        self.discover = DiscoverServices(cfg, self.db, self.lib, self.settings, self.queue, self.pipes, dl, self.cookies, self.providers)
        self.learning = LearningServices(self)  # vocabulary, known words, bookmarks, cue editing, exports, statistics
        self.hub = HubService(self.db, self.settings, self.lib, self.queue, site, hub_transport)


class VideoPatch(BaseModel):
    title: str | None = Field(None, max_length=300)
    categories: list[str] | None = Field(None, max_length=30)
    tags: list[str] | None = Field(None, max_length=50)
    private: bool | None = None  # never share with the community (still synced to the user's own account)
    no_sync: bool | None = None  # keep on this computer only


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


class RedeemBody(BaseModel):
    code: str = Field(min_length=1, max_length=200)


class ExtensionBrowserBody(BaseModel):
    browser: str = Field(default="", max_length=20)
    target: str = Field(default="extensions", pattern="^(extensions|store|xpi)$")


class ExtensionPairBody(BaseModel):
    browser: str = Field(default="", max_length=20)


FOLDER_KEYS = ("storage_root", "library_folders", "library_rev")


class FoldersBody(BaseModel):
    folders: list[str] = Field(max_length=16)  # every library folder, the download folder included
    download: str = Field(max_length=1000)
    rev: int = Field(ge=0)  # the revision this edit started from (see services/folders.py)
    create: bool = False  # create a missing download folder


class OpenUrlBody(BaseModel):
    url: str = Field(max_length=2000)


class FolderPathBody(BaseModel):
    path: str = Field(max_length=1000)


class SecretBody(BaseModel):
    key: str
    value: str = Field(max_length=500)


def create_app(cfg: AppConfig | None = None, downloader: Downloader | None = None,
               stt_factory: Callable[[], SttEngine] | None = None,
               translator_factory: Callable[[], Translator] | None = None,
               start_queue: bool = True, site_probe: Callable[[str], bool] | None = None,
               hub_transport: httpx.BaseTransport | None = None) -> FastAPI:
    cfg = cfg or load_config()
    from ..services.hub.servers import configured_servers
    site = SiteReachability(configured_servers(), probe=site_probe) if site_probe else SiteReachability(configured_servers())  # the dev override applies here too
    if "pytest" in sys.modules and not _under_tmp(cfg.data_dir):
        raise RuntimeError(f"Tests must use a temporary data dir, got {cfg.data_dir}")  # never touch real user data
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    logredact.install()  # query strings (the launch token) never reach the logs
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs must never reach the logs
    svc = Services(cfg, downloader or YtDlpDownloader(cfg.data_dir / "ytdlp"), stt_factory, translator_factory, site, hub_transport)

    mcp = McpRuntime(svc, cfg)  # Agents (MCP): off until the user turns it on in Settings (mcp/runtime.py)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if start_queue:
            svc.queue.start()
            svc.discover.start()
            svc.hub.start()
        async with mcp.running():  # Agents (MCP): session manager + the port file for the stdio launcher
            yield
        svc.hub.stop()
        svc.discover.stop()
        svc.queue.stop()
        svc.pipes.models.close()  # running model downloads keep their verified data for the next start
        svc.pipes.llama.stop()

    app = FastAPI(title=brand.NAME, version=__version__, lifespan=lifespan)
    app.state.svc = svc

    launch_token = cfg.launch_token
    policy = OriginPolicy(cfg.port, dev_origins_from_env())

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
            exempt = (path == "/api/health" or (path in EXTENSION_POSTS and request.method == "POST")  # extension: own token / one-time code
                      or (path in (PAIR_PATH, PAIR_SCRIPT_PATH) and request.method == "GET")  # pairing page: static, holds no secret
                      or path in ("/mcp", "/mcp/"))  # MCP clients carry a bearer token checked by mcp/http.py (loopback, Host and Origin too)
            if not exempt and not (_token_ok(request.cookies.get(LAUNCH_COOKIE)) or _token_ok(request.headers.get("x-pardeh-token"))):
                return JSONResponse({"detail": "launch_token_required"}, status_code=401)
        if (denied := lan.deny(request.method, request.url.path, client, request.cookies.get(LAN_COOKIE))):
            return JSONResponse({"detail": denied[1]}, status_code=denied[0])  # non-loopback needs the LAN setting and token cookie
        if not lan.host_allowed(host, client):  # DNS-rebinding protection (LAN clients may use an IP or this machine's name)
            return JSONResponse({"detail": "Bad host"}, status_code=400)
        if not (policy.port_matches(request.headers.get("host")) or lan.serves_port(request.headers.get("host"))):  # loopback names, LAN IPs: always this server's port
            return JSONResponse({"detail": "Bad host"}, status_code=400)
        path, method = request.url.path, request.method
        if path in EXTENSION_POSTS and method == "POST":
            return await call_next(request)  # extension endpoints: origin + token / one-time code checked in the handler
        origin = request.headers.get("origin")
        if origin and path != "/api/health" and not policy.origin_allowed(origin, request.headers.get("host"), lan.enabled):
            return JSONResponse({"detail": "Bad origin"}, status_code=403)  # another site, another localhost port, "null"
        if path.startswith("/api/") and not policy.csrf_ok(method, request.headers):
            return JSONResponse({"detail": "csrf_header_required"}, status_code=403)  # custom header: not sendable cross-site
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # registered after `guard`, so it also covers its early answers
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        return response

    @app.exception_handler(PardehError)
    async def _domain_error(_: Request, e: PardehError):
        return JSONResponse({"detail": str(e)}, status_code=e.status)

    api = APIRouter(prefix="/api")
    LOCAL = Depends(local_only)  # settings, imports, updater and credentials: this computer only, never a LAN device
    lib, pipes, queue, settings = svc.lib, svc.pipes, svc.queue, svc.settings
    folders = LibraryFolders(settings)

    @api.get("/health")
    def health(challenge: str = Query("", max_length=128, pattern="^[0-9a-f]*$")) -> dict[str, Any]:
        """Identifies this engine without revealing a secret: version, pid and port (the stdio launcher compares them with
        `mcp/engine.json`). With a launch token and a `challenge`, `proof` = sha256(token ":" challenge): a program that took
        over the port cannot compute it, so the desktop shell checks it before handing the token to whatever answers."""
        out: dict[str, Any] = {"status": "ok", "version": __version__, "pid": os.getpid(), "port": cfg.port,
                               "preferred_port": cfg.preferred_port or cfg.port}  # a client (browser extension) can see when a fallback port is in use
        if launch_token and challenge:
            out["proof"] = hashlib.sha256(f"{launch_token}:{challenge}".encode()).hexdigest()
        return out

    if launch_token:
        @api.post("/desktop/shutdown", status_code=202, dependencies=[LOCAL])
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
        return lib.update_video(video_id, body.title, body.categories, body.tags, body.private, body.no_sync)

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

    @api.post("/videos/import", status_code=201, dependencies=[LOCAL])
    def import_video(body: ImportBody):
        return {"id": pipes.import_file(validate_import_path(body.path), body.title, body.copy_file)}

    @api.post("/videos/upload", status_code=201, dependencies=[LOCAL])
    async def upload_video(file: Annotated[UploadFile, File()]):
        name = Path(file.filename or "video").name  # strip any directory part
        if Path(name).suffix.lower() not in VIDEO_EXTS:
            raise Invalid("Not a supported video file")
        target, out = create_unique(settings.storage_root() / "uploads", name)
        try:
            with out:
                shutil.copyfileobj(file.file, out, 1 << 20)
        except BaseException:  # a failed or aborted upload leaves no half file behind
            target.unlink(missing_ok=True)
            raise
        return {"id": pipes.import_file(target, owned=True)}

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
        lib.put_cues(video_id, _lang(lang), [Cue(c.start, c.end, c.text) for c in cues])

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
        return {"count": svc.cookies.save_from_extension(body.decode("utf-8", errors="replace"))}  # content is never logged or echoed

    @api.post("/cookies/redeem")
    def redeem_pairing_code(body: RedeemBody, request: Request):
        """Extension only: trade the one-time code from the pairing page for the pairing token. Throttled like the token check."""
        try:
            token = svc.cookies.redeem(request.headers.get("origin"), body.code)
        except TooManyAttempts:
            return JSONResponse({"detail": "Too many attempts"}, status_code=429)
        if token is None:
            return JSONResponse({"detail": "Forbidden"}, status_code=403)
        return {"token": token, "app": "oly"}

    # ---- companion extension: install help and automatic pairing ----------
    def _desktop_local(request: Request) -> None:
        if not launch_token or not is_loopback(request.client.host if request.client else None):
            raise Invalid("open_link_desktop_only")  # these start programs on this PC: desktop shell and the local user only

    def _browser_or_none(browser_id: str):
        if browser_id and (b := browserext.browser_by_id(browser_id)) is None:
            raise Invalid("unknown_browser")
        return b if browser_id else None

    @api.get("/extension", dependencies=[LOCAL])
    def extension_info():
        folder = browserext.extension_dir()
        return {"path": str(folder) if folder else "", "found": folder is not None, "desktop": bool(launch_token),
                "xpi": browserext.xpi_path(folder) is not None, "link": svc.cookies.link(),
                "browsers": [{"id": b.id, "name": b.name, "kind": b.kind, "extensions_page": b.extensions_page,
                              "store": bool(browserext.store_url(b))} for b in browserext.installed_browsers()]}

    @api.post("/extension/reveal", status_code=204, dependencies=[LOCAL])
    def extension_reveal(request: Request) -> None:
        _desktop_local(request)
        folder = browserext.extension_dir()
        if folder is None:
            raise NotFound("extension")
        browserext.reveal(folder)

    @api.post("/extension/open", status_code=204, dependencies=[LOCAL])
    def extension_open(body: ExtensionBrowserBody, request: Request) -> None:
        """Open a fixed page in a detected browser: its extensions page, its store page (when one is configured) or the signed .xpi."""
        _desktop_local(request)
        b = browserext.browser_by_id(body.browser)
        if b is None:
            raise Invalid("unknown_browser")
        folder = browserext.extension_dir()
        if body.target == "store":
            target = browserext.store_url(b)
        elif body.target == "xpi":
            xpi = browserext.xpi_path(folder) if b.kind == "firefox" else None
            target = xpi.as_uri() if xpi else ""
        else:
            target = b.extensions_page
        if not target or not browserext.launch(b, target):
            raise NotFound("browser")

    @api.post("/extension/pair", dependencies=[LOCAL])
    def extension_pair(body: ExtensionPairBody, request: Request):
        """Open the local pairing page with a fresh one-time code (in the URL fragment) in the chosen or default browser."""
        b = _browser_or_none(body.browser)
        url = f"http://127.0.0.1:{cfg.port}{PAIR_PATH}#{svc.cookies.new_code()}"
        if not launch_token:
            return {"opened": False, "url": url}  # plain web UI: the page itself opens it
        _desktop_local(request)
        if not (b and browserext.launch(b, url)):
            webbrowser.open(url, new=2)
        return {"opened": True}

    @api.post("/cookies/upload", dependencies=[LOCAL])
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

    @api.get("/cookies/status", dependencies=[LOCAL])  # not for LAN devices: reveals the user's browser-cookie setup
    def cookies_status():
        return svc.cookies.status()

    @api.get("/cookies/pairing", dependencies=[LOCAL])
    def cookies_pairing():
        return {"token": svc.cookies.token()}

    @api.post("/cookies/pairing/rotate", dependencies=[LOCAL])
    def cookies_rotate():
        return {"token": svc.cookies.rotate_token()}

    @api.delete("/cookies", status_code=204, dependencies=[LOCAL])
    def cookies_delete():
        svc.cookies.delete()

    # ---- settings & system ----------------------------------------------
    @api.get("/settings", dependencies=[LOCAL])  # paths, provider choices, masked secrets: this computer only
    def get_settings():
        return {"settings": settings.get().model_dump(), "secrets": settings.masked_secrets(),
                "storage_root": str(settings.download_path())}

    PUBLIC_SETTINGS = ("ui_language", "summary_provider", "summary_lang", "summary_length", "auto_update",
                       "tts_voice", "tts_rate", "tts_accent", "tts_pause_video")

    @api.get("/settings/public")
    def get_public_settings():
        """The few presentation settings the UI needs on any device (a phone on the LAN included): no paths, keys or accounts."""
        s = settings.get().model_dump()
        return {"settings": {k: s[k] for k in PUBLIC_SETTINGS}}

    @api.put("/settings", dependencies=[LOCAL])
    def put_settings(patch: dict[str, Any]):
        # The folder list has its own endpoint (validation, revision check). The settings page sends its whole copy back,
        # so these keys are dropped here: a stale copy must never overwrite a newer folder list.
        patch = {k: v for k, v in patch.items() if k not in FOLDER_KEYS}
        try:
            new = settings.update(patch)
        except ValueError as e:
            raise Invalid(str(e)) from e
        return {"settings": new.model_dump(), "storage_root": str(settings.download_path())}

    @api.get("/library/folders", dependencies=[LOCAL])
    def library_folders():
        return folders.listing()

    @api.put("/library/folders", dependencies=[LOCAL])
    def put_library_folders(body: FoldersBody):
        return folders.save(body.folders, body.download, body.rev, body.create)

    @api.post("/library/folders/open", status_code=204, dependencies=[LOCAL])
    def open_library_folder(body: FolderPathBody, request: Request) -> None:
        if not launch_token or not is_loopback(request.client.host if request.client else None):
            raise Invalid("open_link_desktop_only")  # desktop shell and the local user only, like open-link
        folders.open_in_file_manager(body.path)

    @api.put("/settings/secret", status_code=204, dependencies=[LOCAL])
    def put_secret(body: SecretBody):
        if body.key not in SECRET_KEYS:
            raise Invalid("Unknown secret")
        settings.set_secret(body.key, body.value.strip())

    @api.get("/system")
    def system():
        root = settings.download_path()
        try:
            usage = shutil.disk_usage(next(p for p in (root, *root.parents) if p.exists()))  # not created yet on a fresh install
            free, total = usage.free, usage.total
        except (OSError, StopIteration):  # download folder unavailable (unplugged drive): the page still loads and says so
            free = total = 0
        return {"disk_free": free, "disk_total": total, "storage_root": str(root),
                "ytdlp_version": svc.dl.version(), "deno": bool(shutil.which("deno")), "deno_path": shutil.which("deno") or "", "ffmpeg": bool(shutil.which("ffmpeg")), "ffmpeg_path": shutil.which("ffmpeg") or "",
                "version": __version__, "desktop": bool(launch_token), "links": brand.LINKS}

    @api.get("/system/oly")
    def oly_reachability(force: bool = False):
        """Whether pisheyar.com answers from this computer (cached, single flight; see services/reachability.py)."""
        r = site.status(force=force)
        return {"reachable": r.reachable, "checked_at": r.checked_at, "via": r.via, "servers": list(brand.SERVERS)}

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

    @api.post("/system/open-url", status_code=204)
    def open_url(body: OpenUrlBody, request: Request) -> None:
        """Open an https link (allowlisted host or a library video's source) in the system browser; same limits as open-link."""
        if not launch_token or not is_loopback(request.client.host if request.client else None):
            raise Invalid("open_link_desktop_only")
        webbrowser.open(check_openable(body.url, lib.has_source_url), new=2)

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

    app.include_router(ytdlp_api.build_router(svc.ytdlp))  # downloader status, check, update (services/ytdlp_update.py)
    app.include_router(discover_api.build_router(svc.discover))  # summaries, chapters, search, subscriptions, models
    app.include_router(local_models_api.build_router(svc.pipes.models))  # local model manager (Settings > Models)
    app.include_router(hub_api.build_router(svc.hub, bool(launch_token)))  # Pisheyar account, sync, community subtitles
    app.include_router(lan_api.build_router(svc.discover.lan))  # LAN access token and QR
    app.include_router(stats_api.build_router(svc.learning.stats))  # statistics page
    app.include_router(translate_router(svc))  # glossary and translation info (api/translate_api.py)
    app.include_router(learning_router(svc))  # language learning, bookmarks, sprites (api/learning.py)
    app.include_router(mcp_router(mcp))  # Settings > Agents (MCP): clients, tokens, activity (loopback only)
    app.add_route("/mcp", mcp.http, methods=None)  # Streamable HTTP transport; own auth, never CORS (see mcp/http.py)
    app.add_route("/mcp/", mcp.http, methods=None)
    app.include_router(licenses_api.build_router())  # app licence, source offer, third-party notices
    app.include_router(api)

    @app.get(PAIR_PATH, include_in_schema=False)
    def pair_page():
        return HTMLResponse(PAIR_HTML, headers={"Cache-Control": "no-store"})

    @app.get(PAIR_SCRIPT_PATH, include_in_schema=False)
    def pair_script():
        return Response(PAIR_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-store"})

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
