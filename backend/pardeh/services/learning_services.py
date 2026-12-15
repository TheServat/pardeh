"""The learning and viewing-aid services, built once per engine and shared by every front end (REST routes, MCP)."""
from __future__ import annotations

from .anki import AnkiExport
from .audio_export import Mp3Export
from .cue_editor import CueEditor
from .export_files import ExportFiles
from .known_words import KnownWords
from .mkv_export import MkvExport
from .sprites import Sprites
from .stats import Stats
from .subtitle_export import SubtitleExport
from .vocabulary import Vocabulary
from .watching import Watching


def lookup_provider(svc) -> str:
    """Provider used for word meanings (also the cache key). Single switch point: uses the per-task model
    setting `model_for("lookup")` once it exists, else the configured translation provider."""
    model_for = getattr(svc.settings, "model_for", None)
    if callable(model_for):
        choice = model_for("lookup")
        provider = choice[0] if isinstance(choice, (tuple, list)) else getattr(choice, "provider", None)
        if provider:
            return str(provider)
    return svc.settings.get().translation_provider


class LearningServices:
    def __init__(self, svc) -> None:
        self.vocab = Vocabulary(svc.db, svc.pipes.translator, lambda: lookup_provider(svc))
        self.watching = Watching(svc.db, svc.lib)
        self.sprites = Sprites(svc.lib)
        self.editor = CueEditor(svc.lib)
        self.known = KnownWords(svc.db, svc.lib)
        self.files = ExportFiles(svc.settings.storage_root)
        self.anki = AnkiExport(svc.db, svc.lib, self.files, svc.queue)
        self.mp3 = Mp3Export(svc.lib, self.files, svc.queue)
        self.mkv = MkvExport(svc.lib, self.watching, self.files, svc.queue)
        self.subs = SubtitleExport(svc.lib, self.watching, self.files)
        self.stats = Stats(svc.db)
