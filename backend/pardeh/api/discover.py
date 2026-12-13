"""HTTP layer for summaries, chapters, subtitle search, subscriptions and the model catalogue."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..domain.errors import Invalid
from ..services.discover import DiscoverServices

Provider = Literal["ollama", "openrouter", "gemini"]
Lang = Literal["fa", "en"]
Length = Literal["short", "detailed"]


class SummaryBody(BaseModel):
    lang: Lang = "fa"
    length: Length = "short"
    provider: Provider | None = None
    force: bool = False


class ChaptersBody(BaseModel):
    lang: Lang = "fa"
    provider: Provider | None = None
    force: bool = False


class SubscriptionBody(BaseModel):
    url: str = Field(max_length=2048)
    max_height: int | None = Field(None, ge=144, le=4320)
    auto_subs: bool = True
    translate: bool = False
    backfill: int = Field(3, ge=0, le=50)


class SubscriptionPatch(BaseModel):
    max_height: int | None = Field(None, ge=144, le=4320)
    auto_subs: bool | None = None
    translate: bool | None = None
    paused: bool | None = None


def build_router(d: DiscoverServices) -> APIRouter:
    r = APIRouter(prefix="/api")

    # ---- summaries -----------------------------------------------------------------
    @r.get("/videos/{video_id}/summary")
    def get_summary(video_id: int, lang: Lang = "fa", length: Length = "short"):
        return d.summaries.get(video_id, lang, length)

    @r.post("/videos/{video_id}/summary", status_code=202)
    def make_summary(video_id: int, body: SummaryBody):
        return d.summaries.submit(video_id, body.lang, body.length, body.provider, body.force)

    @r.get("/videos/{video_id}/summary.md")
    def summary_md(video_id: int, lang: Lang = "fa", length: Length = "short"):
        text, name = d.summaries.markdown(video_id, lang, length)
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @r.delete("/videos/{video_id}/summary", status_code=204)
    def delete_summary(video_id: int, lang: Lang = "fa", length: Length = "short"):
        d.summaries.delete(video_id, lang, length)

    # ---- chapters ------------------------------------------------------------------
    @r.get("/videos/{video_id}/chapters")
    def get_chapters(video_id: int):
        return d.chapters.get(video_id)

    @r.post("/videos/{video_id}/chapters/generate", status_code=202)
    def generate_chapters(video_id: int, body: ChaptersBody):
        return d.chapters.submit(video_id, body.lang, body.provider, body.force)

    @r.delete("/videos/{video_id}/chapters", status_code=204)
    def delete_chapters(video_id: int):
        d.chapters.delete(video_id)

    # ---- search --------------------------------------------------------------------
    @r.get("/search")
    def search(q: Annotated[str, Query(max_length=200)] = "", lang: Annotated[str, Query(pattern="^(|fa|en)$")] = "",
               limit: Annotated[int, Query(ge=1, le=40)] = 40):
        return d.search.search(q, lang, limit)

    @r.post("/search/reindex")
    def reindex():
        return {"indexed": d.search.backfill()}

    # ---- subscriptions -------------------------------------------------------------
    @r.get("/subscriptions")
    def list_subscriptions():
        return d.subs.list()

    @r.post("/subscriptions", status_code=201)
    def add_subscription(body: SubscriptionBody):
        return d.subs.add(body.url, body.max_height, body.auto_subs, body.translate, body.backfill)

    @r.patch("/subscriptions/{sub_id}")
    def patch_subscription(sub_id: int, body: SubscriptionPatch):
        return d.subs.update(sub_id, body.model_dump(exclude_none=True))

    @r.delete("/subscriptions/{sub_id}", status_code=204)
    def delete_subscription(sub_id: int):
        d.subs.delete(sub_id)

    @r.post("/subscriptions/{sub_id}/check", status_code=202)
    def check_subscription(sub_id: int):
        return d.subs.check_now(sub_id)

    # ---- model catalogue -----------------------------------------------------------
    @r.get("/models")
    def models(provider: Provider, task: str | None = None):
        if task is not None and task not in ("translate", "polish", "summary", "chapters", "lookup"):
            raise Invalid("Unknown task")
        return d.models.list(provider, task)

    return r
