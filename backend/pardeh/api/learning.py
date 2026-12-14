"""HTTP routes for language learning and viewing aids (validation + delegation only)."""
from __future__ import annotations

from fastapi import APIRouter, Query
from starlette.background import BackgroundTask
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..adapters import shell
from ..domain.errors import NotFound
from ..services.anki import AnkiExport
from ..services.audio_export import Mp3Export
from ..services.cue_editor import CueEditor
from ..services.export_files import ExportFiles, require_kind, safe_name
from ..services.known_words import KnownWords
from ..services.library import LANGS
from ..services.mkv_export import MkvExport
from ..services.subtitle_export import SubtitleExport
from ..services.sprites import Sprites
from ..services.vocabulary import Vocabulary
from ..services.watching import MAX_NOTE, Watching
from ..domain.errors import Invalid


class WordBody(BaseModel):
    word: str = Field(min_length=1, max_length=60)
    meaning: str = Field("", max_length=500)
    sentence: str = Field("", max_length=2000)
    sentence_fa: str = Field("", max_length=2000)
    video_id: int | None = None
    at: float = Field(0, ge=0, le=1e7)


class KnownBody(BaseModel):
    word: str = Field(min_length=1, max_length=60)


class ReviewBody(BaseModel):
    quality: int = Field(ge=0, le=3)
    seen_reps: int = Field(ge=0, le=100000)


class BookmarkBody(BaseModel):
    at: float = Field(ge=0, le=1e7)
    note: str = Field("", max_length=MAX_NOTE)


class NoteBody(BaseModel):
    note: str = Field(max_length=MAX_NOTE)


class OffsetBody(BaseModel):
    offset: float = Field(ge=-120, le=120)


class CueEditBody(BaseModel):
    text: str = Field(max_length=2000)
    expected: str | None = Field(None, max_length=2000)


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


def learning_router(svc) -> APIRouter:
    vocab = Vocabulary(svc.db, svc.pipes.translator, lambda: lookup_provider(svc))
    watching = Watching(svc.db, svc.lib)
    sprites = Sprites(svc.lib)
    editor = CueEditor(svc.lib)
    known = KnownWords(svc.db, svc.lib)
    files = ExportFiles(svc.settings.storage_root)
    anki = AnkiExport(svc.db, svc.lib, files, svc.queue)
    mp3 = Mp3Export(svc.lib, files, svc.queue)
    mkv = MkvExport(svc.lib, watching, files, svc.queue)
    subs = SubtitleExport(svc.lib, watching, files)
    r = APIRouter(prefix="/api")

    def lang(value: str) -> str:
        if value not in LANGS:
            raise Invalid("Unsupported language")
        return value

    # ---- words ---------------------------------------------------------
    @r.get("/words/lookup")
    def lookup(word: str = Query(min_length=1, max_length=60)):
        return vocab.lookup(word)

    @r.post("/vocabulary", status_code=201)
    def save_word(body: WordBody):
        return vocab.save(body.word, body.meaning, body.sentence, body.sentence_fa, body.video_id, body.at)

    @r.get("/vocabulary")
    def list_words(q: str = Query("", max_length=100), due: bool = False, limit: int = 200, offset: int = 0):
        return {"items": vocab.list(q, due, limit, offset), **vocab.counts()}

    @r.delete("/vocabulary/{word_id}", status_code=204)
    def delete_word(word_id: int):
        vocab.delete(word_id)

    @r.post("/vocabulary/{word_id}/review")
    def review_word(word_id: int, body: ReviewBody):
        return vocab.review(word_id, body.quality, body.seen_reps)

    # ---- known words and comprehension ---------------------------------
    @r.post("/words/known")
    def mark_known(body: KnownBody):
        return {"lemma": known.mark(body.word)}

    @r.delete("/words/known/{word}", status_code=204)
    def unmark_known(word: str):
        known.unmark(word)

    @r.get("/videos/{video_id}/words")
    def word_statuses(video_id: int):
        return known.statuses(video_id)

    @r.get("/videos/{video_id}/comprehension")
    def comprehension(video_id: int):
        return known.comprehension(video_id)

    @r.get("/library/comprehension")
    def library_comprehension():
        return known.library()

    # ---- bookmarks, offsets, continue watching ------------------------
    @r.get("/videos/{video_id}/bookmarks")
    def bookmarks(video_id: int):
        return watching.bookmarks(video_id)

    @r.post("/videos/{video_id}/bookmarks", status_code=201)
    def add_bookmark(video_id: int, body: BookmarkBody):
        return watching.add_bookmark(video_id, body.at, body.note)

    @r.patch("/videos/{video_id}/bookmarks/{bookmark_id}")
    def note_bookmark(video_id: int, bookmark_id: int, body: NoteBody):
        return watching.set_note(video_id, bookmark_id, body.note)

    @r.delete("/videos/{video_id}/bookmarks/{bookmark_id}", status_code=204)
    def delete_bookmark(video_id: int, bookmark_id: int):
        watching.delete_bookmark(video_id, bookmark_id)

    @r.get("/videos/{video_id}/offsets")
    def offsets(video_id: int):
        return watching.offsets(video_id)

    @r.put("/videos/{video_id}/offsets/{track}")
    def set_offset(video_id: int, track: str, body: OffsetBody):
        return watching.set_offset(video_id, track, body.offset)

    @r.get("/continue")
    def continue_watching(limit: int = 20):
        return watching.continue_watching(limit)

    # ---- cue editing ---------------------------------------------------
    @r.put("/videos/{video_id}/subtitles/{track}/cues/{index}")
    def edit_cue(video_id: int, track: str, index: int, body: CueEditBody):
        cues = editor.edit(video_id, lang(track), index, body.text, body.expected)
        return {"index": index, "text": cues[index].text}

    # ---- file manager --------------------------------------------------
    @r.post("/videos/{video_id}/reveal", status_code=204)
    def reveal(video_id: int):
        """Open the folder of the video file (the app is local-only; the path is read from the database, never from the request)."""
        path = svc.lib.abs_path(svc.lib.raw_video(video_id)["file_path"])
        if path is None or not path.is_file():
            raise NotFound("Video file not available")
        if not shell.reveal_in_file_manager(path):
            raise Invalid("Could not open the file manager")

    # ---- exports (background jobs, one-time download links) -------------
    @r.post("/exports/anki", status_code=202)
    def export_anki():
        return anki.submit()

    @r.post("/videos/{video_id}/export/mp3", status_code=202)
    def export_mp3(video_id: int):
        return mp3.submit(video_id)

    @r.post("/videos/{video_id}/export/mkv", status_code=202)
    def export_mkv(video_id: int):
        return mkv.submit(video_id)

    @r.get("/exports/link")
    def export_link(kind: str, video_id: int | None = None, lang: str = "en", offset: bool = False):
        path, name, delete_after = export_target(kind, video_id, lang, offset)
        return {"url": f"/api/files/{files.issue(path, name, delete_after)}"}

    @r.get("/files/{token}")
    def download_file(token: str):
        link = files.take(token)
        task = BackgroundTask(link.path.unlink, missing_ok=True) if link.delete_after else None
        return FileResponse(link.path, filename=link.filename, background=task)

    def export_target(kind: str, video_id: int | None, lang: str = "en", offset: bool = False):
        require_kind(kind)
        if kind == "anki":
            path = anki.ready_path()
            if path is None:
                raise NotFound("Export not ready")
            return path, "pardeh-words" + path.suffix, True
        if video_id is None:
            raise Invalid("video_id is required")
        if kind == "mp3":
            path = mp3.path(video_id)
            if not path.is_file():
                raise NotFound("Export not ready")
            return path, safe_name(svc.lib.raw_video(video_id)["title"]) + ".mp3", False  # the cached file stays
        if kind == "mkv":
            path = mkv.path(video_id)
            if not path.is_file():
                raise NotFound("Export not ready")
            return path, safe_name(svc.lib.raw_video(video_id)["title"]) + ".mkv", True  # large: removed after the download
        path, name = subs.build(video_id, lang, kind, offset)  # srt | vtt, written fresh for this one link
        return path, name, True

    # ---- seek-bar sprites ---------------------------------------------
    @r.get("/videos/{video_id}/sprite")
    def sprite_info(video_id: int):
        return sprites.info(video_id)

    @r.get("/videos/{video_id}/sprite.jpg")
    def sprite_image(video_id: int):
        svc.lib.raw_video(video_id)
        path = sprites.path(video_id)
        if not path.is_file():
            raise NotFound("Sprite not ready")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    return r
