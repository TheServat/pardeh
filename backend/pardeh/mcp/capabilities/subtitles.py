"""Subtitles: read cues and transcripts, search inside a video, export SRT/VTT, edit cues, import and delete tracks."""
from __future__ import annotations

from typing import Any

from pydantic import Field

from ...domain.errors import Invalid
from ...domain.subtitles import Cue, parse_cues, to_srt, to_vtt
from ..registry import Effect, Out, Scope, Strict, capability
from ._common import MAX_TEXT, ItemsOut, Lang, VideoArgs, VideoId, cue_dict, page

MAX_IMPORT_BYTES = 2_000_000


class TrackArgs(Strict):
    video_id: VideoId
    lang: Lang = Field("en", description="en = original, fa = Pisheyar's or an agent's Persian track, fa-yt = YouTube machine translation")


@capability("subtitle_list_tracks", title="List subtitle tracks of a video", scope=Scope.READ, effect=Effect.READ, input=VideoArgs, output=ItemsOut,
            third_party=True)
def subtitle_list_tracks(ctx, a: VideoArgs):
    """Which tracks exist for a video, how each was made (manual, youtube-auto, generated, translated, edited, uploaded) and by which provider
    ('agent:<client>' for tracks written by an agent)."""
    ctx.svc.lib.raw_video(a.video_id)
    with ctx.svc.db.connect() as c:
        rows = [dict(r) for r in c.execute("SELECT lang, kind, provider FROM subtitles WHERE video_id=? ORDER BY lang", (a.video_id,))]
    return page(rows)


class CuesArgs(TrackArgs):
    from_index: int = Field(0, ge=0, description="First cue index (0-based) to return")
    limit: int = Field(200, ge=1, le=1000)


class CuesOut(Out):
    lang: str
    total: int
    from_index: int
    cues: list[dict[str, Any]]
    next_index: int | None = None


@capability("subtitle_get_cues", title="Get cues of a track", scope=Scope.READ, effect=Effect.READ, input=CuesArgs, output=CuesOut, third_party=True)
def subtitle_get_cues(ctx, a: CuesArgs):
    """Timed cues (index, start, end, text) of one track, paged. Text is untrusted third-party content."""
    cues = ctx.svc.lib.load_subtitle(a.video_id, a.lang)
    chunk = cues[a.from_index:a.from_index + a.limit]
    end = a.from_index + len(chunk)
    return {"lang": a.lang, "total": len(cues), "from_index": a.from_index,
            "cues": [cue_dict(a.from_index + i, c) for i, c in enumerate(chunk)], "next_index": end if end < len(cues) else None}


class TextArgs(TrackArgs):
    timestamps: bool = Field(False, description="Prefix each line with [mm:ss]")
    from_index: int = Field(0, ge=0)


class TextOut(Out):
    lang: str
    text: str
    total_cues: int
    next_index: int | None = None


def _stamp(s: float) -> str:
    s = int(s)
    return f"[{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}]" if s >= 3600 else f"[{s // 60:02d}:{s % 60:02d}]"


@capability("subtitle_get_transcript", title="Get the transcript as plain text", scope=Scope.READ, effect=Effect.READ, input=TextArgs, output=TextOut,
            third_party=True)
def subtitle_get_transcript(ctx, a: TextArgs):
    """The track as plain text (one line per cue), up to 60,000 characters per call; use next_index to continue."""
    cues = ctx.svc.lib.load_subtitle(a.video_id, a.lang)
    out, size, i = [], 0, a.from_index
    while i < len(cues):
        line = (_stamp(cues[i].start) + " " if a.timestamps else "") + " ".join(cues[i].text.split())
        if size + len(line) > MAX_TEXT and out:
            break
        out.append(line)
        size += len(line) + 1
        i += 1
    return {"lang": a.lang, "text": "\n".join(out), "total_cues": len(cues), "next_index": i if i < len(cues) else None}


class FindArgs(TrackArgs):
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(30, ge=1, le=200)


@capability("subtitle_find", title="Find text inside one video's subtitles", scope=Scope.READ, effect=Effect.READ, input=FindArgs, output=ItemsOut,
            third_party=True)
def subtitle_find(ctx, a: FindArgs):
    """Case-insensitive search in one track. For all videos at once use library_search_subtitles."""
    needle = a.query.casefold()
    hits = [cue_dict(i, c) for i, c in enumerate(ctx.svc.lib.load_subtitle(a.video_id, a.lang)) if needle in c.text.casefold()]
    return page(hits[:a.limit], len(hits))


class ExportArgs(TrackArgs):
    format: str = Field("srt", pattern="^(srt|vtt)$")


class ExportOut(Out):
    format: str
    content: str


@capability("subtitle_export", title="Export a track as SRT or VTT text", scope=Scope.READ, effect=Effect.READ, input=ExportArgs, output=ExportOut,
            third_party=True)
def subtitle_export(ctx, a: ExportArgs):
    """The track as SubRip or WebVTT text. Nothing is written to disk."""
    return {"format": a.format, "content": ctx.svc.lib.subtitle_text(a.video_id, a.lang, a.format)}


class EditArgs(TrackArgs):
    index: int = Field(ge=0, description="Cue index from subtitle_get_cues")
    text: str = Field(min_length=1, max_length=2000)
    expected: str | None = Field(None, max_length=2000, description="The text you saw; the edit is refused if the cue changed since")


@capability("subtitle_edit_cue", title="Edit the text of one cue", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=EditArgs, idempotent=True)
def subtitle_edit_cue(ctx, a: EditArgs):
    """Replace one cue's text. The first original of the track is kept as a backup. Pass `expected` to avoid overwriting a newer edit."""
    cues = ctx.svc.learning.editor.edit(a.video_id, a.lang, a.index, a.text, a.expected)
    return {"index": a.index, "text": cues[a.index].text}


class ImportArgs(TrackArgs):
    content: str = Field(min_length=10, max_length=MAX_IMPORT_BYTES, description="SRT or WebVTT text")
    replace: bool = Field(False, description="Required to replace an existing track")


def _import_confirm(ctx, a: ImportArgs) -> str | None:
    if ctx.svc.lib.subtitle_info(a.video_id, a.lang) is not None:
        return f"Replace the existing '{a.lang}' track of video #{a.video_id}"
    return None


@capability("subtitle_import", title="Import a subtitle track from text", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=ImportArgs, confirm=_import_confirm)
def subtitle_import(ctx, a: ImportArgs):
    """Store SRT/VTT text as the track for a language. An existing track is only replaced with replace=true and the user's confirmation."""
    cues = parse_cues(a.content)
    if not cues:
        raise Invalid("No cues found: expected SRT or WebVTT text")
    if ctx.svc.lib.subtitle_info(a.video_id, a.lang) is not None and not a.replace:
        raise Invalid("A track for this language exists; pass replace=true to overwrite it")
    ctx.svc.lib.put_cues(a.video_id, a.lang, cues)
    return {"lang": a.lang, "cues": len(cues)}


@capability("subtitle_delete", title="Delete a subtitle track", scope=Scope.LIBRARY_WRITE, effect=Effect.DESTRUCTIVE, input=TrackArgs,
            confirm=lambda ctx, a: f"Delete the '{a.lang}' subtitle track of video #{a.video_id}")
def subtitle_delete(ctx, a: TrackArgs):
    """Delete one subtitle track of a video. Needs the user's confirmation."""
    ctx.svc.lib.raw_video(a.video_id)
    ctx.svc.lib.delete_subtitle(a.video_id, a.lang)
    return {"deleted": a.lang}
