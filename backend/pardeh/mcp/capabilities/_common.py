"""Shared pieces of the capability modules: field types, paging and small projections. No business logic."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from ..registry import Out, Strict

VideoId = Annotated[int, Field(ge=1, le=2**53, description="Video id from library_list")]
Lang = Literal["fa", "en", "fa-yt"]
SummaryLang = Literal["fa", "en"]
Length = Literal["short", "detailed"]
Limit = Annotated[int, Field(ge=1, le=100, description="Maximum number of items")]
Offset = Annotated[int, Field(ge=0, le=100000)]
MAX_TEXT = 60_000  # characters of subtitle text returned by one call (an agent pages with from_index for more)


class VideoArgs(Strict):
    video_id: VideoId


class ItemsOut(Out):
    items: list[Any]
    total: int | None = None


def page(items: list[Any], total: int | None = None) -> dict[str, Any]:
    return {"items": items, "total": len(items) if total is None else total}


def video_brief(v: dict[str, Any]) -> dict[str, Any]:
    """What an agent needs to refer to a video (no file paths)."""
    keys = ("id", "title", "duration", "status", "playable", "youtube_id", "source_url", "channel", "position", "watched_at",
            "categories", "tags", "subtitles", "has_thumb", "created_at")
    return {k: v.get(k) for k in keys if k in v}


def cue_dict(i: int, c: Any) -> dict[str, Any]:
    return {"index": i, "start": round(c.start, 3), "end": round(c.end, 3), "text": c.text}
