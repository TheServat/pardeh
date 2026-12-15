"""Schemas for everything the Hub sends us. Every response is validated here before any of it is used (trust boundary)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HLC = r"^\d{15}\.\d{5}$"


class _In(BaseModel):
    model_config = ConfigDict(extra="ignore")


class DeviceCode(_In):
    device_code: str = Field(min_length=20, max_length=200)
    user_code: str = Field(min_length=3, max_length=32)
    expires_in: int = Field(ge=1, le=7200)
    interval: int = Field(default=5, ge=1, le=60)
    verification_uri: str = Field(max_length=300)


class DeviceToken(_In):
    access_token: str = Field(min_length=10, max_length=500)
    token_type: str = "Bearer"


class Problem(_In):
    title: str = ""
    detail: str | None = None
    error: str | None = None


class Me(_In):
    id: int
    name: str = Field(max_length=200)
    email: str = Field(max_length=320)
    role: Literal["user", "moderator", "admin"] = "user"


class SyncChange(_In):
    collection: str = Field(max_length=24)
    record_id: str = Field(max_length=36)
    hlc: str = Field(pattern=HLC)
    deleted: bool = False
    device_id: str = Field(max_length=40)
    server_seq: int = Field(ge=0)
    data: dict | None = None


class SyncPull(_In):
    changes: list[SyncChange] = Field(max_length=500)
    cursor: int = Field(ge=0)
    has_more: bool
    full_resync_required: bool = False


class Accepted(_In):
    collection: str
    record_id: str
    server_seq: int = 0


class Rejected(_In):
    collection: str | None = None
    record_id: str | None = None
    reason: str = ""


class SyncPushResult(_In):
    accepted: list[Accepted] = []
    rejected: list[Rejected] = []
    cursor: int = 0


class SyncStatus(_In):
    cursor: int = 0
    bytes: int = 0
    quota_bytes: int = 0


class LibraryWriteResult(_In):
    result: Literal["accepted", "duplicate", "stale"]
    server_seq: int = 0
    hlc: str = Field(default="", max_length=21)
    device_id: str = Field(default="", max_length=40)


class LibraryTrackInfo(_In):
    lang: str = Field(max_length=12)
    track_id: str = Field(max_length=40)
    hlc: str = Field(pattern=HLC)
    device_id: str = Field(max_length=40)
    deleted: bool = False
    size: int = 0
    meta: dict | None = None


class LibraryVideoInfo(_In):
    title: str | None = Field(default=None, max_length=300)
    duration_s: int | None = None
    position_s: float | None = None
    watched: bool | None = None


class LibraryItem(_In):
    yt_id: str = Field(max_length=20)
    server_seq: int = Field(ge=0)
    hlc: str = Field(pattern=HLC)
    device_id: str = Field(max_length=40)
    deleted: bool = False
    video: LibraryVideoInfo | None = None
    tracks: list[LibraryTrackInfo] = Field(default=[], max_length=32)


class LibraryPage(_In):
    items: list[LibraryItem] = Field(max_length=200)
    cursor: int = Field(ge=0)
    has_more: bool
    full_resync_required: bool = False


class LookupVideo(_In):
    id: int


class LookupMatch(_In):
    video: LookupVideo
    confidence: float = 0
    via: str = ""


class LookupResponse(_In):
    matches: list[LookupMatch] = Field(max_length=50)


class CommunityTrack(_In):
    id: int
    kind: str
    language: str = Field(max_length=12)
    default_revision_id: int | None = None


class CommunityVideo(_In):
    id: int
    tracks: list[CommunityTrack] = Field(default=[], max_length=64)


class RevisionMeta(_In):
    model: str | None = Field(default=None, max_length=120)
    provider: str | None = Field(default=None, max_length=60)
    mode: str | None = Field(default=None, max_length=60)
    cost: float | None = None


class RevisionAuthor(_In):
    id: int | None = None
    name: str | None = Field(default=None, max_length=200)


class CommunityRevision(_In):
    id: int
    parent_id: int | None = None
    author: RevisionAuthor | None = None
    stars_count: int = 0
    stars_average: float | None = None
    score: float = 0
    size: int = 0
    is_default: bool = False
    meta: RevisionMeta | None = None
    created_at: str | None = None


class CommunityTrackDetail(_In):
    id: int
    language: str
    revisions: list[CommunityRevision] = Field(default=[], max_length=500)


class UploadResult(_In):
    track_id: int
    created: bool = False
    revision: CommunityRevision
