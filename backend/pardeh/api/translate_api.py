"""HTTP routes for the per-video translation glossary and how a translated track was made (validation + delegation only)."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..services.glossary import MAX_TERMS, clean_terms


class TermBody(BaseModel):
    en: str = Field(min_length=1, max_length=80)
    fa: str = Field("", max_length=80)
    keep: bool = False


class GlossaryBody(BaseModel):
    terms: list[TermBody] = Field(max_length=MAX_TERMS)


def translate_router(svc) -> APIRouter:
    lib, pipes = svc.lib, svc.pipes
    r = APIRouter(prefix="/api")

    @r.get("/videos/{video_id}/glossary")
    def get_glossary(video_id: int):
        lib.raw_video(video_id)  # 404 for an unknown video
        return pipes.glossaries.get(video_id) or {"transcript_hash": "", "terms": [], "edited": False}

    @r.put("/videos/{video_id}/glossary")
    def put_glossary(video_id: int, body: GlossaryBody):
        """Saved as the user's own: later extraction never overwrites it. The next translation uses it."""
        lib.raw_video(video_id)
        pipes.glossaries.save_edited(video_id, clean_terms([t.model_dump() for t in body.terms]))
        return pipes.glossaries.get(video_id)

    @r.delete("/videos/{video_id}/glossary", status_code=204)
    def reset_glossary(video_id: int):
        lib.raw_video(video_id)
        pipes.glossaries.reset(video_id)

    @r.get("/videos/{video_id}/translation/{lang}")
    def translation_info(video_id: int, lang: str):
        """Mode, model, tokens, estimated cost and Google-fallback sentences of a translated track (null for older tracks)."""
        lib.raw_video(video_id)
        return {"info": pipes.tinfo.get(video_id, lang)}

    return r
