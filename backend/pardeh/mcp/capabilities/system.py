"""System status and the Hub (community subtitles, sync) when the engine has a Hub service."""
from __future__ import annotations

import shutil
from typing import Literal

from pydantic import Field

from ...version import __version__
from ..registry import Effect, Scope, Strict, capability
from ._common import VideoArgs


@capability("system_info", title="Pisheyar status", scope=Scope.READ, effect=Effect.READ)
def system_info(ctx, a):
    """Version, free disk space, whether ffmpeg is available, how many agents are connected and which agent features work now."""
    root = ctx.svc.settings.storage_root()
    usage = shutil.disk_usage(root)
    return {"version": __version__, "disk_free": usage.free, "disk_total": usage.total, "ffmpeg": bool(shutil.which("ffmpeg")),
            "agents_connected": len(ctx.runtime.sessions.live(ctx.runtime.tokens.is_valid)),
            "sampling_available": ctx.runtime.sampling.reason_unavailable() is None, "hub": getattr(ctx.svc, "hub", None) is not None}


# ---- Hub: only present when the engine has a `hub` service (the hub-client branch) ----------------------------------------
@capability("hub_status", title="Hub account and sync status", scope=Scope.READ, effect=Effect.READ, requires="hub")
def hub_status(ctx, a):
    """Whether the user is signed in to the Hub, the last sync and any error. Tokens are never included."""
    return ctx.svc.hub.status()


@capability("hub_sync_now", title="Sync with the Hub now", scope=Scope.JOBS, effect=Effect.NETWORK, requires="hub", idempotent=True)
def hub_sync_now(ctx, a):
    """Ask the Hub client to sync (queued; repeated requests collapse into one)."""
    ctx.svc.hub.request_sync()
    return {"queued": True}


@capability("community_subtitles_list", title="Community subtitles for a video", scope=Scope.READ, effect=Effect.NETWORK, input=VideoArgs, requires="hub",
            third_party=True)
def community_subtitles_list(ctx, a: VideoArgs):
    """Subtitle revisions other users shared for this video on the Hub."""
    return ctx.svc.hub.community.listing(a.video_id)


class CommunityApplyArgs(VideoArgs):
    lang: Literal["fa", "en"]
    revision_id: int | None = Field(None, ge=1, description="A specific revision; default: the best one")


@capability("community_subtitles_apply", title="Use a community subtitle track", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=CommunityApplyArgs,
            requires="hub",
            confirm=lambda ctx, a: (f"Replace the existing '{a.lang}' track of video #{a.video_id} with a community revision"
                                    if ctx.svc.lib.subtitle_info(a.video_id, a.lang) is not None else None))
def community_subtitles_apply(ctx, a: CommunityApplyArgs):
    """Download a community track and store it for the video. Replacing an existing track needs the user's confirmation."""
    return ctx.svc.hub.community.apply(a.video_id, a.lang, a.revision_id)
