"""Wiring of the discovery features (summaries, chapters, search, subscriptions, LAN access, model catalogue)."""
from __future__ import annotations

from ..adapters.db import Database
from ..adapters.ytdlp import Downloader
from ..config import AppConfig
from .chapters import ChapterService
from .cookies import CookieStore
from .jobs import JobQueue
from .lan import LanAccess
from .library import Library
from .llm_factory import LlmFactory
from .model_catalog import ModelCatalog
from .pipelines import Pipelines
from .search import SearchIndex
from .settings import SettingsStore
from .subscriptions import SubscriptionService
from .summaries import SummaryService


class DiscoverServices:
    def __init__(self, cfg: AppConfig, db: Database, lib: Library, settings: SettingsStore, queue: JobQueue,
                 pipes: Pipelines, dl: Downloader, cookies: CookieStore, providers=None) -> None:
        self.llms = LlmFactory(settings, providers)
        self.summaries = SummaryService(db, lib, queue, self.llms)
        self.chapters = ChapterService(db, lib, queue, self.llms)
        self.search = SearchIndex(db, lambda vid, lang: lib.load_subtitle(vid, lang))
        self.subs = SubscriptionService(db, settings, queue, pipes, dl, cookies)
        self.lan = LanAccess(cfg, settings)
        self.models = ModelCatalog(cfg, settings)
        def on_probe(vid: int, probe) -> None:  # channel first: chapters are optional and may raise
            lib.set_channel(vid, getattr(probe, "channel", ""))
            self.chapters.save_youtube(vid, probe.chapters)
        pipes.on_probe = on_probe

    def use_llm_factory(self, factory) -> None:
        """Swap the LLM factory (tests inject fakes)."""
        self.llms = self.summaries.llms = self.chapters.llms = factory

    def start(self) -> None:
        self.search.start_backfill()  # index subtitle tracks that predate the search feature
        self.subs.start()

    def stop(self) -> None:
        self.subs.stop()
