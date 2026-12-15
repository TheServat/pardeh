"""Library: videos, tags and categories, playlists, bookmarks, subscriptions, downloads of YouTube links."""
from __future__ import annotations

import json
import re

from typing import Any

from pydantic import Field

from ...services.library import validate_import_path
from ..registry import Effect, Out, Scope, Strict, capability
from ._common import ItemsOut, Limit, Offset, VideoArgs, VideoId, page, video_brief


# ---- reading ------------------------------------------------------------------------------------------------------
class ListArgs(Strict):
    q: str = Field("", max_length=200, description="Words in the title or source URL")
    category: str = Field("", max_length=80)
    tag: str = Field("", max_length=80)
    playlist_id: int | None = Field(None, ge=1)
    limit: Limit = 30
    offset: Offset = 0


@capability("library_list", title="List videos", scope=Scope.READ, effect=Effect.READ, input=ListArgs, output=ItemsOut, third_party=True)
def library_list(ctx, a: ListArgs):
    """List videos in the user's library, newest first. Filter by title text, category, tag or playlist."""
    rows = ctx.svc.lib.list_videos(a.q, a.category, a.tag, a.playlist_id, a.limit, a.offset)
    return page([video_brief(v) for v in rows])


@capability("library_get_video", title="Get video details", scope=Scope.READ, effect=Effect.READ, input=VideoArgs, third_party=True)
def library_get_video(ctx, a: VideoArgs):
    """Details of one video: title, duration, tags, categories, which subtitle tracks exist (and who made them), watch state."""
    v = video_brief(ctx.svc.lib.get_video(a.video_id))
    v["chapters"] = ctx.svc.discover.chapters.get(a.video_id)["chapters"]
    return {"video": v}


class SearchArgs(Strict):
    q: str = Field(min_length=1, max_length=200, description="Words to find inside subtitles (all videos)")
    lang: str = Field("", pattern="^(|fa|en)$")
    limit: int = Field(20, ge=1, le=40)


@capability("library_search_subtitles", title="Search inside all subtitles", scope=Scope.READ, effect=Effect.READ, input=SearchArgs,
            third_party=True)
def library_search_subtitles(ctx, a: SearchArgs):
    """Full-text search across every subtitle track. Returns matching videos with timestamps and highlighted snippets."""
    return ctx.svc.discover.search.search(a.q, a.lang, a.limit)


@capability("library_list_labels", title="List categories and tags", scope=Scope.READ, effect=Effect.READ, third_party=True)
def library_list_labels(ctx, a):
    """All categories and tags with the number of videos each has."""
    return {"categories": ctx.svc.lib.names("categories"), "tags": ctx.svc.lib.names("tags")}


class ContinueArgs(Strict):
    limit: Limit = 10


@capability("library_continue_watching", title="Continue watching", scope=Scope.READ, effect=Effect.READ, input=ContinueArgs,
            output=ItemsOut, third_party=True)
def library_continue_watching(ctx, a: ContinueArgs):
    """Videos the user started and has not finished, most recent first."""
    return page(ctx.svc.learning.watching.continue_watching(a.limit))


# ---- adding -------------------------------------------------------------------------------------------------------
class AddYoutubeArgs(Strict):
    url: str = Field(max_length=2048, description="A youtube.com / youtu.be video or playlist URL. Other sites are refused.")


@capability("library_add_youtube", title="Download a YouTube video or playlist", scope=Scope.JOBS, effect=Effect.NETWORK,
            input=AddYoutubeArgs, idempotent=True, long_running=True)
def library_add_youtube(ctx, a: AddYoutubeArgs):
    """Queue a download of a YouTube video or playlist into the library (same URL rules as the app: YouTube hosts only).
    Returns the job; follow it with job_get or job_wait. Adding a URL that is already queued returns the same job."""
    return {"job": ctx.svc.pipes.submit_url(a.url)}


class ImportArgs(Strict):
    path: str = Field(max_length=1024, description="Absolute path of a video file on this computer (mp4, mkv, webm, mov, avi, m4v)")
    title: str | None = Field(None, max_length=300)
    copy_file: bool = Field(False, description="Copy the file into Pisheyar's storage instead of using it where it is")


class IdOut(Out):
    id: int


@capability("library_import_file", title="Import a local video file", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=ImportArgs, output=IdOut)
def library_import_file(ctx, a: ImportArgs):
    """Add a video file from this computer to the library (absolute path, no '..', a video extension: the same rules as the app)."""
    return {"id": ctx.svc.pipes.import_file(validate_import_path(a.path), a.title, a.copy_file)}


# ---- editing ------------------------------------------------------------------------------------------------------
class UpdateArgs(Strict):
    video_id: VideoId
    title: str | None = Field(None, max_length=300)
    categories: list[str] | None = Field(None, max_length=30, description="Replaces all categories when given")
    tags: list[str] | None = Field(None, max_length=50, description="Replaces all tags when given")


@capability("library_update_video", title="Edit title, categories and tags", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=UpdateArgs,
            idempotent=True)
def library_update_video(ctx, a: UpdateArgs):
    """Change a video's title and/or replace its category and tag lists. Only the fields you pass change."""
    return {"video": video_brief(ctx.svc.lib.update_video(a.video_id, a.title, a.categories, a.tags))}


class WatchedArgs(Strict):
    video_id: VideoId
    watched: bool


@capability("library_set_watched", title="Mark watched or unwatched", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=WatchedArgs, idempotent=True)
def library_set_watched(ctx, a: WatchedArgs):
    """Mark a video as watched or not watched (an absolute value; repeating it changes nothing)."""
    ctx.svc.lib.set_watched(a.video_id, a.watched)
    return {}


@capability("library_delete_video", title="Delete a video", scope=Scope.LIBRARY_WRITE, effect=Effect.DESTRUCTIVE, input=VideoArgs,
            confirm=lambda ctx, a: f"Delete video #{a.video_id} (its title, untrusted text from the video: {_title(ctx, a.video_id)}), its downloaded file and all its subtitles")
def library_delete_video(ctx, a: VideoArgs):
    """Delete a video from the library with its downloaded file and subtitles (imported files left in place are kept).
    Cannot be undone. Needs the user's confirmation."""
    ctx.svc.lib.delete_video(a.video_id)
    return {"deleted": a.video_id}


def _title(ctx, video_id: int) -> str:
    """The video title for a confirmation prompt. It is third-party text (a YouTube title can say anything), so it is cut
    short, stripped of control characters and markup, and shown as one quoted JSON string, never as free prompt text."""
    try:
        raw = str(ctx.svc.lib.raw_video(video_id)["title"])
    except Exception:  # noqa: BLE001 - the confirmation text is best effort; the action itself reports a missing video
        return '"?"'
    clean = re.sub(r"[\x00-\x1f\x7f<>`]+", " ", raw)
    clean = " ".join(clean.split())[:60]
    return json.dumps(clean, ensure_ascii=False)


# ---- playlists ----------------------------------------------------------------------------------------------------
class PlaylistArgs(Strict):
    playlist_id: int = Field(ge=1)


class PlaylistCreateArgs(Strict):
    name: str = Field(min_length=1, max_length=200)
    video_ids: list[int] = Field([], max_length=500)


class PlaylistRenameArgs(PlaylistArgs):
    name: str = Field(min_length=1, max_length=200)


class PlaylistItemArgs(PlaylistArgs):
    video_id: VideoId


class PlaylistOrderArgs(PlaylistArgs):
    video_ids: list[int] = Field(max_length=500, description="The complete new order; videos not listed are removed")


def _playlist(ctx, pid: int) -> dict[str, Any]:
    pl = ctx.svc.lib.get_playlist(pid)
    return {"playlist": {"id": pl["id"], "name": pl["name"], "source_url": pl["source_url"], "videos": [video_brief(v) for v in pl["videos"]]}}


@capability("playlist_list", title="List playlists", scope=Scope.READ, effect=Effect.READ, output=ItemsOut, third_party=True)
def playlist_list(ctx, a):
    """All playlists with their video counts."""
    return page(ctx.svc.lib.list_playlists())


@capability("playlist_get", title="Get a playlist", scope=Scope.READ, effect=Effect.READ, input=PlaylistArgs, third_party=True)
def playlist_get(ctx, a: PlaylistArgs):
    """One playlist with its videos in order."""
    return _playlist(ctx, a.playlist_id)


@capability("playlist_create", title="Create a playlist", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=PlaylistCreateArgs)
def playlist_create(ctx, a: PlaylistCreateArgs):
    """Create a playlist, optionally with videos in order."""
    pid = ctx.svc.lib.create_playlist(a.name)
    if a.video_ids:
        ctx.svc.lib.set_playlist_items(pid, a.video_ids)
    return _playlist(ctx, pid)


@capability("playlist_rename", title="Rename a playlist", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=PlaylistRenameArgs, idempotent=True)
def playlist_rename(ctx, a: PlaylistRenameArgs):
    """Rename a playlist."""
    ctx.svc.lib.get_playlist(a.playlist_id)
    ctx.svc.lib.rename_playlist(a.playlist_id, a.name)
    return _playlist(ctx, a.playlist_id)


@capability("playlist_add_video", title="Add a video to a playlist", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=PlaylistItemArgs)
def playlist_add_video(ctx, a: PlaylistItemArgs):
    """Append a video to a playlist (fails with conflict when it is already in it)."""
    ctx.svc.lib.add_to_playlist(a.playlist_id, a.video_id)
    return _playlist(ctx, a.playlist_id)


@capability("playlist_remove_video", title="Remove a video from a playlist", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=PlaylistItemArgs,
            idempotent=True)
def playlist_remove_video(ctx, a: PlaylistItemArgs):
    """Remove a video from a playlist (the video stays in the library)."""
    ctx.svc.lib.remove_from_playlist(a.playlist_id, a.video_id)
    return _playlist(ctx, a.playlist_id)


@capability("playlist_reorder", title="Set the order of a playlist", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=PlaylistOrderArgs,
            idempotent=True)
def playlist_reorder(ctx, a: PlaylistOrderArgs):
    """Replace the playlist content with exactly this ordered list of video ids."""
    ctx.svc.lib.set_playlist_items(a.playlist_id, a.video_ids)
    return _playlist(ctx, a.playlist_id)


@capability("playlist_delete", title="Delete a playlist", scope=Scope.LIBRARY_WRITE, effect=Effect.DESTRUCTIVE, input=PlaylistArgs,
            confirm=lambda ctx, a: f"Delete playlist #{a.playlist_id} (the videos stay in the library)")
def playlist_delete(ctx, a: PlaylistArgs):
    """Delete a playlist (its videos stay in the library). Needs the user's confirmation."""
    ctx.svc.lib.get_playlist(a.playlist_id)
    ctx.svc.lib.delete_playlist(a.playlist_id)
    return {"deleted": a.playlist_id}


# ---- bookmarks ----------------------------------------------------------------------------------------------------
class BookmarkAddArgs(Strict):
    video_id: VideoId
    at: float = Field(ge=0, le=1e7, description="Seconds into the video")
    note: str = Field("", max_length=500)


class BookmarkDeleteArgs(Strict):
    video_id: VideoId
    bookmark_id: int = Field(ge=1)


@capability("bookmark_list", title="List bookmarks of a video", scope=Scope.READ, effect=Effect.READ, input=VideoArgs, output=ItemsOut, third_party=True)
def bookmark_list(ctx, a: VideoArgs):
    """Bookmarks (moment + note) of a video."""
    return page(ctx.svc.learning.watching.bookmarks(a.video_id))


@capability("bookmark_add", title="Add a bookmark", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=BookmarkAddArgs, idempotent=True)
def bookmark_add(ctx, a: BookmarkAddArgs):
    """Bookmark a moment (one bookmark per 0.1 s slot; adding again updates the note)."""
    return {"bookmark": ctx.svc.learning.watching.add_bookmark(a.video_id, a.at, a.note)}


@capability("bookmark_delete", title="Delete a bookmark", scope=Scope.LIBRARY_WRITE, effect=Effect.WRITE, input=BookmarkDeleteArgs, idempotent=True)
def bookmark_delete(ctx, a: BookmarkDeleteArgs):
    """Delete one bookmark (repeating it changes nothing)."""
    ctx.svc.learning.watching.delete_bookmark(a.video_id, a.bookmark_id)
    return {}


# ---- subscriptions ------------------------------------------------------------------------------------------------
class SubAddArgs(Strict):
    url: str = Field(max_length=2048, description="A YouTube channel or playlist URL")
    max_height: int | None = Field(None, ge=144, le=4320)
    auto_subs: bool = True
    translate: bool = False
    backfill: int = Field(3, ge=0, le=50, description="How many recent videos to download at first")


class SubIdArgs(Strict):
    subscription_id: int = Field(ge=1)


class SubUpdateArgs(SubIdArgs):
    max_height: int | None = Field(None, ge=144, le=4320)
    auto_subs: bool | None = None
    translate: bool | None = None
    paused: bool | None = None


@capability("subscription_list", title="List subscriptions", scope=Scope.READ, effect=Effect.READ, output=ItemsOut, third_party=True)
def subscription_list(ctx, a):
    """Channels and playlists Pisheyar follows, with their state and last check."""
    return page(ctx.svc.discover.subs.list())


@capability("subscription_add", title="Subscribe to a channel or playlist", scope=Scope.JOBS, effect=Effect.NETWORK, input=SubAddArgs, idempotent=True)
def subscription_add(ctx, a: SubAddArgs):
    """Follow a YouTube channel or playlist: Pisheyar checks it regularly and downloads new videos."""
    return {"subscription": ctx.svc.discover.subs.add(a.url, a.max_height, a.auto_subs, a.translate, a.backfill)}


@capability("subscription_update", title="Change a subscription", scope=Scope.JOBS, effect=Effect.WRITE, input=SubUpdateArgs, idempotent=True)
def subscription_update(ctx, a: SubUpdateArgs):
    """Change a subscription: quality, subtitles, translate, or pause/resume. Only the fields you pass change."""
    patch = a.model_dump(exclude_none=True, exclude={"subscription_id"})
    return {"subscription": ctx.svc.discover.subs.update(a.subscription_id, patch)}


@capability("subscription_check", title="Check a subscription now", scope=Scope.JOBS, effect=Effect.NETWORK, input=SubIdArgs, idempotent=True)
def subscription_check(ctx, a: SubIdArgs):
    """Check a subscription for new videos now (queued as a job)."""
    return {"job": ctx.svc.discover.subs.check_now(a.subscription_id)}


@capability("subscription_delete", title="Delete a subscription", scope=Scope.JOBS, effect=Effect.DESTRUCTIVE, input=SubIdArgs,
            confirm=lambda ctx, a: f"Stop following subscription #{a.subscription_id} (downloaded videos stay)")
def subscription_delete(ctx, a: SubIdArgs):
    """Stop following a channel or playlist (downloaded videos stay). Needs the user's confirmation."""
    ctx.svc.discover.subs.delete(a.subscription_id)
    return {"deleted": a.subscription_id}
