"""Job handlers: resolve URLs, download videos + subtitles, generate and translate subtitles."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Callable

from ..adapters import media
from ..adapters.db import Database
from ..adapters.stt import SttEngine, create_engine
from ..adapters.translators import (GeminiTranslator, GoogleTranslator, OllamaTranslator,
                                    OpenRouterTranslator, Translator, _LlmTranslator)
from ..adapters.ytdlp import Downloader
from ..domain.errors import Cancelled, InsufficientSpace, Invalid
from ..domain.subtitles import auto_captions_to_cues, parse_cues, plan_subtitles
from ..domain.urls import validate_http_url, youtube_video_id
from ..config import AppConfig
from .cookies import CookieStore
from .jobs import JobContext, JobQueue
from .library import Library
from .settings import SettingsStore, TaskModel
from .sentences import TranslationCache
from .glossary import GlossaryStore
from .translate_modes import Env as TranslationEnv, InfoStore, run as run_translation

log = logging.getLogger("pardeh.pipelines")
DISK_MARGIN = 500 * 1024 * 1024


class Pipelines:
    def __init__(self, cfg: AppConfig, lib: Library, settings: SettingsStore, queue: JobQueue, dl: Downloader, cookies: CookieStore,
                 stt_factory: Callable[[], SttEngine] | None = None,
                 translator_factory: Callable[[], Translator] | None = None) -> None:
        self.cookies = cookies
        self.tcache = TranslationCache(lib.db)
        self.glossaries, self.tinfo = GlossaryStore(lib.db), InfoStore(lib.db)
        self.cfg, self.lib, self.settings, self.queue, self.dl = cfg, lib, settings, queue, dl
        self._stt_factory = stt_factory
        self._translator_factory = translator_factory
        self._stt: tuple[tuple, SttEngine] | None = None
        self.on_probe: Callable[[int, object], None] | None = None  # hook(video_id, probe) set by the chapters feature
        queue.handlers.update(resolve=self.resolve, download=self.download, transcribe=self.transcribe, translate=self.translate, subtitles=self.refetch_subtitles)

    # ---- enqueue helpers (used by the API) -----------------------------
    def submit_url(self, url: str) -> dict:
        url = validate_http_url(url)
        job, _ = self.queue.enqueue("resolve", f"resolve:{url}", {"url": url}, url)
        return job

    def submit_transcribe(self, video_id: int) -> dict:
        v = self.lib.raw_video(video_id)
        job, _ = self.queue.enqueue("transcribe", f"transcribe:{video_id}", {"video_id": video_id}, v["title"])
        return job

    def submit_translate(self, video_id: int, src: str = "en", dst: str = "fa") -> dict:
        if (src, dst) != ("en", "fa"):
            raise Invalid("Only English to Persian translation is supported")
        v = self.lib.raw_video(video_id)
        job, _ = self.queue.enqueue("translate", f"translate:{video_id}:{dst}", {"video_id": video_id, "src": src, "dst": dst}, v["title"])
        return job

    # ---- factories -------------------------------------------------------
    def stt(self) -> SttEngine:
        if self._stt_factory:
            return self._stt_factory()
        s = self.settings.get()
        key = (s.stt_engine, s.stt_model, s.stt_device, s.stt_compute_type)
        if self._stt is None or self._stt[0] != key:
            self._stt = (key, create_engine(*key, self.cfg.models_dir))
        return self._stt[1]

    def translator(self) -> Translator:
        if self._translator_factory:
            return self._translator_factory()
        s = self.settings.get()
        return self._llm_translator(s, s.model_for("translate")) or GoogleTranslator()

    def _llm_translator(self, s, tm) -> _LlmTranslator | None:
        """The per-task provider and model (settings.model_for) as a translator; None for the free Google provider."""
        if tm.provider == "ollama":
            return OllamaTranslator(s.ollama_url, tm.model, s.ollama_num_ctx)
        if tm.provider == "openrouter":
            return OpenRouterTranslator(self.settings.secret("openrouter_api_key"), tm.model)
        if tm.provider == "gemini":
            return GeminiTranslator(self.settings.secret("gemini_api_key"), tm.model)
        return None

    # ---- handlers --------------------------------------------------------
    def resolve(self, ctx: JobContext) -> None:
        url = ctx.payload["url"]
        s = self.settings.get()
        ctx.progress(0.0, "contacting YouTube")
        self.dl.set_cookies(s.cookies_from_browser, s.cookies_file or self.cookies.path_if_present())
        probe = self.dl.probe(url, s.download_max_height)
        if ctx.cancel.is_set():
            raise Cancelled()
        if probe.kind == "video":
            self._queue_video(probe.id, probe.title, probe.duration, probe.url)
            return
        playlist_id = self.lib.create_playlist(probe.title, url)
        ids = []
        for e in probe.entries:
            ids.append(self.lib.upsert_youtube_video(e.id, e.title, e.duration, e.url))
        self.lib.set_playlist_items(playlist_id, ids)  # preserves YouTube order
        for e in probe.entries:
            self._queue_video(e.id, e.title, e.duration, e.url)

    def _queue_video(self, yt_id: str, title: str, duration: float, url: str, options: dict | None = None) -> None:
        """`options` (max_height, auto_subs, translate) come from a subscription; absent means the global settings."""
        existing = self.lib.find_by_youtube_id(yt_id)
        if existing is not None and existing["status"] == "ready":
            return  # dedupe: already downloaded
        vid = self.lib.upsert_youtube_video(yt_id, title, duration, url)
        self.queue.enqueue("download", f"download:{yt_id}", {"video_id": vid, "url": url, "yt_id": yt_id, **(options or {})}, title)

    def queue_video(self, yt_id: str, title: str, duration: float, url: str, options: dict | None = None) -> None:
        self._queue_video(yt_id, title, duration, url, options)

    def download(self, ctx: JobContext) -> None:
        p = ctx.payload
        yt_id, url, vid = p["yt_id"], p["url"], p["video_id"]
        s = self.settings.get()
        root = self.settings.storage_root()
        self.dl.set_cookies(s.cookies_from_browser, s.cookies_file or self.cookies.path_if_present())
        max_height = p.get("max_height") or s.download_max_height
        probe = self.dl.probe(url, max_height)
        self._check_space(root, probe.est_bytes)
        dest = root / "videos" / yt_id
        ctx.progress(0.0, "downloading")
        res = self.dl.download(url, dest, max_height, ctx.progress, ctx.cancel)
        self.lib.mark_ready(vid, self.lib.rel(res.file), self.lib.rel(res.thumb) if res.thumb else None, res.title, res.duration or None)
        if self.on_probe:
            try:  # chapters are a bonus: never fail a download because of them
                self.on_probe(vid, probe)
            except Exception as e:
                log.warning("chapters not stored: %s", type(e).__name__)
        if p.get("auto_subs", True):
            self._fetch_subtitles(vid, url, dest, s.default_sub_langs, probe)
        have_en = self.lib.subtitle_info(vid, "en") is not None
        if p.get("translate"):  # subscription asked for Persian: the translate job generates English first when missing
            self.queue.enqueue("translate", f"translate:{vid}:fa", {"video_id": vid, "src": "en", "dst": "fa"}, res.title)
        elif not have_en and p.get("auto_subs", True):  # most important feature: generate English when none exists
            self.queue.enqueue("transcribe", f"transcribe:{vid}", {"video_id": vid}, res.title)

    def _fetch_subtitles(self, vid: int, url: str, dest: Path, langs: list[str], probe) -> None:
        plan = plan_subtitles(probe.manual_subs, probe.auto_subs, list(langs))
        if not plan:
            return
        try:  # subtitles are best effort; a rate limit must not fail the video
            found = self.dl.fetch_subtitles(url, dest, [yt for yt, _ in plan], probe)
        except Exception as e:
            log.warning("subtitle fetch failed: %s", e)
            return
        for yt_lang, track in plan:
            if yt_lang not in found:
                continue
            kind, path = found[yt_lang]
            content = path.read_text("utf-8", errors="replace")
            cues = parse_cues(content)
            if kind == "auto":  # rolling captions: rebuild sentence-aligned cues from the word timing
                cues = auto_captions_to_cues(content)
                kind = "youtube-mt" if track == "fa-yt" else "youtube-auto"
            if cues:
                self.lib.save_subtitle(vid, track, kind, cues)

    def submit_subtitle_fetch(self, video_id: int) -> dict:
        v = self.lib.raw_video(video_id)
        if not v["source_url"]:
            raise Invalid("This video has no source URL")
        job, _ = self.queue.enqueue("subtitles", f"subtitles:{video_id}", {"video_id": video_id}, v["title"])
        return job

    def refetch_subtitles(self, ctx: JobContext) -> None:
        """Re-fetch YouTube subtitles for an already downloaded video (no media download)."""
        vid = ctx.payload["video_id"]
        v = self.lib.raw_video(vid)
        s = self.settings.get()
        ctx.progress(0.0, "contacting YouTube")
        self.dl.set_cookies(s.cookies_from_browser, s.cookies_file or self.cookies.path_if_present())
        probe = self.dl.probe(v["source_url"], s.download_max_height)
        dest = self.settings.storage_root() / "videos" / (v["youtube_id"] or str(vid))
        self._fetch_subtitles(vid, v["source_url"], dest, s.default_sub_langs, probe)

    def _check_space(self, root: Path, need: int) -> None:
        free = shutil.disk_usage(root).free
        if need and free < need * 1.2 + DISK_MARGIN:
            raise InsufficientSpace(f"Not enough disk space: need ~{need // 2**20} MB, free {free // 2**20} MB")

    def transcribe(self, ctx: JobContext) -> None:
        vid = ctx.payload["video_id"]
        v = self.lib.raw_video(vid)
        path = self.lib.abs_path(v["file_path"])
        if path is None or not path.exists():
            raise Invalid("Video file is missing")
        ctx.progress(0.0, "preparing")
        cues = self.stt().transcribe(path, None, ctx.progress, ctx.cancel)
        if not cues:
            raise Invalid("No speech detected")
        self.lib.save_subtitle(vid, "en", "generated", cues)

    def translate(self, ctx: JobContext) -> None:
        vid, src, dst = ctx.payload["video_id"], ctx.payload["src"], ctx.payload["dst"]
        if self.lib.subtitle_info(vid, src) is None:
            self.transcribe(ctx)  # no English yet: generate it first (same GPU lane slot)
        cues = self.lib.load_subtitle(vid, src)
        s = self.settings.get()
        mode = s.effective_mode()
        env = self._translation_env(s, mode, vid, ctx, src, dst)
        if mode == "local" and hasattr(env.local, "warm"):
            ctx.progress(0.0, "loading model")
            env.local.warm()
        result = run_translation(mode, cues, env)
        out, info = result.cues, result.info
        used = info["mode"]
        if used == "google" and s.polish_with_llm:  # the old optional second pass keeps working in the plain Google mode
            out = self._polish(ctx, cues, out)
        llm_provider = s.model_for("translate").provider if s.model_for("translate").provider != "google" else s.model_for("polish").provider
        provider = {"google": "google", "google+llm-fix": "google+llm-fix", "llm": llm_provider, "local": "ollama"}[used]
        provider += "+polish" if used == "google" and s.polish_with_llm else ""
        self.lib.save_subtitle(vid, dst, "translated", out, provider)
        self.tinfo.save(vid, dst, info)
        ctx.final_message = result.summary()

    def _translation_env(self, s, mode: str, vid: int, ctx: JobContext, src: str, dst: str) -> TranslationEnv:
        """The providers each mode needs. An injected translator factory (tests) serves every role."""
        checkpoint = self.lib.subtitle_file(vid, dst).with_suffix(".partial.json")
        if self._translator_factory:
            tr = self._translator_factory()
            llm = tr if hasattr(tr, "complete_json") else None
            return TranslationEnv(s, self.tcache, self.glossaries, tr, llm, llm, tr, vid, ctx.progress, ctx.cancel, checkpoint, src=src, dst=dst)
        tm, pm = s.model_for("translate"), s.model_for("polish")
        llm = self._llm_translator(s, tm) or self._llm_translator(s, pm)  # "llm" without an LLM translate task uses the polish task's model
        fixer = self._llm_translator(s, pm)
        local = self._llm_translator(s, tm if tm.provider == "ollama" else TaskModel(provider="ollama", model=s.ollama_model))
        return TranslationEnv(s, self.tcache, self.glossaries, GoogleTranslator(), llm, fixer, local, vid, ctx.progress, ctx.cancel, checkpoint,
                              src=src, dst=dst)

    def _polish(self, ctx: JobContext, en: list[Cue], fa: list[Cue]) -> list[Cue]:
        """Optional second pass: an LLM fixes idioms using the English context (best effort, keeps timing)."""
        s = self.settings.get()
        llm = self._llm_translator(s, s.model_for("polish"))
        if llm is None:
            return fa
        out = list(fa)
        n = s.translate_batch_size * 2
        for lo in range(0, len(fa), n):
            if ctx.cancel.is_set():
                raise Cancelled()
            hi = min(lo + n, len(fa))
            try:
                fixed = llm.polish([c.text for c in en[lo:hi]], [c.text for c in fa[lo:hi]])
            except Exception as e:  # polishing is optional: keep the draft on any failure
                log.warning("polish skipped: %s", e)
                continue
            if len(fixed) == hi - lo:
                out[lo:hi] = [Cue(c.start, c.end, f.strip() or c.text) for c, f in zip(fa[lo:hi], fixed)]
        return out

    # ---- local import --------------------------------------------------
    def import_file(self, path: Path, title: str | None = None, copy: bool = False) -> int:
        root = self.settings.storage_root()
        if copy:
            dest = root / "uploads" / path.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            path = dest
        stored = self.lib.rel(path) if root in path.resolve().parents else str(path.resolve())
        dur = media.probe_duration(path)
        vid = self.lib.add_local_video(title or path.stem, dur, stored)
        thumb = root / "thumbs" / f"{vid}.jpg"
        if media.make_thumbnail(path, thumb, min(2.0, dur / 2)):
            self.lib.set_thumb(vid, self.lib.rel(thumb))
        return vid
