"""Resources and resource templates: read-only views an agent can attach to a conversation."""
from __future__ import annotations

from typing import Any

from ...domain.errors import Invalid
from ...domain.subtitles import to_vtt
from ..registry import Scope, resource
from .jobs import public_job
from .library import video_brief
from .settings import view as settings_view
from .subtitles import _stamp


def _lang(value: str) -> str:
    if value not in ("en", "fa", "fa-yt"):
        raise Invalid("Unsupported language")
    return value


def _id(value: str) -> int:
    if not value.isdigit() or len(value) > 12:
        raise Invalid("Invalid id")
    return int(value)


@resource("oly://library", name="Library (latest 100 videos)", third_party=True)
def r_library(ctx) -> Any:
    """The newest videos in the user's library."""
    return [video_brief(v) for v in ctx.svc.lib.list_videos(limit=100)]


@resource("oly://video/{id}", name="Video", third_party=True)
def r_video(ctx, id: str) -> Any:
    """One video's details: title, tags, subtitle tracks and who made them, chapters."""
    v = video_brief(ctx.svc.lib.get_video(_id(id)))
    v["chapters"] = ctx.svc.discover.chapters.get(_id(id))["chapters"]
    return v


@resource("oly://video/{id}/subtitles/{lang}", name="Subtitle track (WebVTT)", mime="text/vtt", third_party=True)
def r_subtitles(ctx, id: str, lang: str) -> Any:
    """A subtitle track as WebVTT."""
    return to_vtt(ctx.svc.lib.load_subtitle(_id(id), _lang(lang)))


@resource("oly://video/{id}/transcript/{lang}", name="Transcript (plain text with timestamps)", mime="text/plain", third_party=True)
def r_transcript(ctx, id: str, lang: str) -> Any:
    """A track as plain text, one line per cue with [mm:ss]. Capped at 200,000 characters."""
    cues = ctx.svc.lib.load_subtitle(_id(id), _lang(lang))
    return "\n".join(f"{_stamp(c.start)} {' '.join(c.text.split())}" for c in cues)[:200_000]


@resource("oly://video/{id}/summary/{lang}", name="Summary (Markdown)", mime="text/markdown", third_party=True)
def r_summary(ctx, id: str, lang: str) -> Any:
    """The short summary in fa or en."""
    if lang not in ("fa", "en"):
        raise Invalid("Unsupported language")
    return ctx.svc.discover.summaries.get(_id(id), lang, "short")["markdown"]


@resource("oly://video/{id}/glossary", name="Translation glossary", third_party=True)
def r_glossary(ctx, id: str) -> Any:
    """The terms Pisheyar keeps consistent when translating this video."""
    return ctx.svc.pipes.glossaries.get(_id(id)) or {"terms": [], "edited": False}


@resource("oly://vocabulary", name="Saved vocabulary (latest 200)", third_party=True)
def r_vocabulary(ctx) -> Any:
    return {"items": ctx.svc.learning.vocab.list("", False, 200, 0), **ctx.svc.learning.vocab.counts()}


@resource("oly://vocabulary/due", name="Words due for review", third_party=True)
def r_due(ctx) -> Any:
    return {"items": ctx.svc.learning.vocab.list("", True, 100, 0), **ctx.svc.learning.vocab.counts()}


@resource("oly://stats", name="Learning statistics")
def r_stats(ctx) -> Any:
    return ctx.svc.learning.stats.overview()


@resource("oly://jobs", name="Recent jobs", third_party=True)
def r_jobs(ctx) -> Any:
    return [public_job(j) for j in ctx.svc.queue.list(50)]


@resource("oly://settings", name="Settings an agent may see")
def r_settings(ctx) -> Any:
    return settings_view(ctx)


@resource("oly://models", name="Local models")
def r_models(ctx) -> Any:
    return ctx.svc.pipes.models.list()


@resource("oly://requests", name="Work waiting for an agent", third_party=True)
def r_requests(ctx) -> Any:
    return ctx.runtime.agent.waiting()


# keep the unused-import linter honest: Scope documents that every resource here is read-only
_ = Scope.READ
