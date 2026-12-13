"""Vocabulary -> Anki deck (.apkg via genanki, or a TSV + media zip when genanki is unavailable)."""
from __future__ import annotations

import html
import logging
import os
import shutil
import zipfile
from pathlib import Path
from typing import Any

from ..adapters.db import Database
from ..adapters.ffrun import MediaError, run_ffmpeg
from ..domain.errors import Invalid
from ..domain.subtitles import Cue, parse_cues
from .export_files import ExportFiles
from .jobs import JobContext, JobQueue
from .library import Library

log = logging.getLogger(__name__)
PAD = 0.3            # seconds of audio before and after the cue
FFMPEG_TIMEOUT = 90  # per clip
MODEL_ID = 1_607_392_319
DECK_ID = 2_059_400_110

try:  # optional at run time: without it the export falls back to TSV + media
    import genanki
except ImportError:  # pragma: no cover - exercised by monkeypatching in tests
    genanki = None  # type: ignore[assignment]


def cue_bounds(cues: list[Cue], at: float, sentence: str) -> tuple[float, float]:
    """The cue a saved word came from: the one starting nearest to `at` (and containing the sentence when several are close)."""
    near = sorted(cues, key=lambda c: abs(c.start - at))[:3]
    for c in near:
        if abs(c.start - at) < 1.5 and sentence and sentence.split()[0].lower() in c.text.lower():
            return c.start, c.end
    if near and abs(near[0].start - at) < 1.5:
        return near[0].start, near[0].end
    return at, at + 4.0


class AnkiExport:
    KIND = "export_anki"

    def __init__(self, db: Database, lib: Library, files: ExportFiles, queue: JobQueue) -> None:
        self.db, self.lib, self.files, self.queue = db, lib, files, queue
        queue.LANE_OF[self.KIND] = "media"  # ffmpeg work has its own lane so it never waits behind speech recognition
        queue.handlers[self.KIND] = self.run

    def submit(self) -> dict[str, Any]:
        job, _ = self.queue.enqueue(self.KIND, "export:anki", {}, "Anki")  # idempotent: one export at a time
        return job

    def ready_path(self) -> Path | None:
        for name in ("anki.apkg", "anki.zip"):
            p = self.files.exports_dir() / name
            if p.is_file():
                return p
        return None

    # ---- job -----------------------------------------------------------
    def _rows(self) -> list[dict[str, Any]]:
        with self.db.connect() as c:
            return [dict(r) for r in c.execute(
                "SELECT w.*, v.file_path FROM vocabulary w LEFT JOIN videos v ON v.id=w.video_id ORDER BY w.id")]

    def _media(self, row: dict[str, Any], work: Path, cancel, cache: dict[int, list[Cue]]) -> tuple[str | None, str | None]:
        """(audio file name, image file name) inside `work`; None for what could not be made."""
        src = self.lib.abs_path(row["file_path"])
        if src is None or not src.is_file():
            return None, None
        vid = row["video_id"]
        if vid not in cache:
            try:
                cache[vid] = self.lib.load_subtitle(vid, "en")
            except Exception:  # no English track: fall back to a fixed window
                cache[vid] = []
        start, end = cue_bounds(cache[vid], row["at"], row["sentence"])
        a_start, a_end = max(0.0, start - PAD), end + PAD
        audio, image = f"pardeh-{row['id']}.mp3", f"pardeh-{row['id']}.jpg"
        try:
            run_ffmpeg(["-ss", f"{a_start:.3f}", "-t", f"{a_end - a_start:.3f}", "-i", str(src), "-vn", "-c:a", "libmp3lame", "-q:a", "5", str(work / audio)],
                       FFMPEG_TIMEOUT, cancel)
        except MediaError:
            audio = None
        try:
            run_ffmpeg(["-ss", f"{(start + end) / 2:.3f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(work / image)],
                       FFMPEG_TIMEOUT, cancel)
        except MediaError:
            image = None
        return (audio if audio and (work / audio).is_file() else None), (image if image and (work / image).is_file() else None)

    def run(self, ctx: JobContext) -> None:
        rows = self._rows()
        if not rows:
            raise Invalid("No saved words to export")
        self.files.sweep()
        for old in ("anki.apkg", "anki.zip"):
            (self.files.exports_dir() / old).unlink(missing_ok=True)
        work = self.files.exports_dir() / f"anki-work-{ctx.job_id}"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            cache: dict[int, list[Cue]] = {}
            notes: list[dict[str, str]] = []
            for i, row in enumerate(rows):
                if ctx.cancel.is_set():
                    from ..domain.errors import Cancelled
                    raise Cancelled()
                audio, image = self._media(row, work, ctx.cancel, cache)
                notes.append({"word": row["word"], "meaning": row["meaning"], "sentence": row["sentence"], "sentence_fa": row["sentence_fa"],
                              "audio": audio or "", "image": image or ""})
                ctx.progress((i + 1) / (len(rows) + 1), f"{i + 1}/{len(rows)}")
            out = build_package(notes, work)
            os.replace(out, self.files.exports_dir() / out.name)  # atomic publish
        finally:
            shutil.rmtree(work, ignore_errors=True)  # temporary clips and frames never stay behind


def _field(text: str) -> str:
    return html.escape(text, quote=False)


def build_package(notes: list[dict[str, str]], work: Path) -> Path:
    """Write the deck into `work` and return its path (.apkg, or .zip with cards.tsv + media/ without genanki)."""
    if genanki is not None:
        model = genanki.Model(
            MODEL_ID, "Pardeh word",
            fields=[{"name": n} for n in ("Word", "Meaning", "Sentence", "SentenceFa", "Audio", "Image")],
            templates=[{"name": "Word to meaning",
                        "qfmt": '<div class="w">{{Word}}</div><div class="s">{{Sentence}}</div>{{Audio}}',
                        "afmt": '{{FrontSide}}<hr id="answer"><div class="m" dir="rtl">{{Meaning}}</div><div class="s" dir="rtl">{{SentenceFa}}</div>{{Image}}'}],
            css=".w{font-size:28px;font-weight:700}.s{margin-top:8px;color:#555}.m{font-size:22px;margin-top:8px}img{max-width:100%}")
        deck = genanki.Deck(DECK_ID, "Pardeh")
        media: list[str] = []
        for n in notes:
            audio = f"[sound:{n['audio']}]" if n["audio"] else ""
            image = f'<img src="{n["image"]}">' if n["image"] else ""
            deck.add_note(genanki.Note(model=model, fields=[_field(n["word"]), _field(n["meaning"]), _field(n["sentence"]), _field(n["sentence_fa"]), audio, image],
                                       guid=genanki.guid_for(n["word"], n["sentence"])))
            media += [str(work / n[k]) for k in ("audio", "image") if n[k]]
        pkg = genanki.Package(deck)
        pkg.media_files = media
        out = work / "anki.apkg"
        pkg.write_to_file(str(out))
        return out
    out = work / "anki.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        lines = ["\t".join(x.replace("\t", " ").replace("\n", " ") for x in (n["word"], n["meaning"], n["sentence"], n["sentence_fa"],
                                                                           f"[sound:{n['audio']}]" if n["audio"] else "", f'<img src="{n["image"]}">' if n["image"] else ""))
                 for n in notes]
        z.writestr("cards.tsv", "\n".join(lines) + "\n")
        for n in notes:
            for k in ("audio", "image"):
                if n[k]:
                    z.write(work / n[k], f"media/{n[k]}")
    return out
