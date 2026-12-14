"""HTTP route of the statistics page (delegation only)."""
from __future__ import annotations

from fastapi import APIRouter

from ..services.stats import Stats


def build_router(stats: Stats) -> APIRouter:
    r = APIRouter(prefix="/api")

    @r.get("/stats")
    def overview():
        return stats.overview()

    return r
