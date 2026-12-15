"""LAN access endpoints. Management is loopback-only; /enter is the one door a phone uses."""
from __future__ import annotations

import io

import segno
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from ..services.lan import COOKIE, LanAccess, TooManyAttempts, is_loopback


class EnterBody(BaseModel):
    token: str = Field(max_length=200)


def build_router(lan: LanAccess) -> APIRouter:
    r = APIRouter(prefix="/api/lan")

    def local_only(request: Request) -> JSONResponse | None:
        if not is_loopback(request.client.host if request.client else None):
            return JSONResponse({"detail": "Only available on this computer"}, status_code=403)
        return None

    @r.get("")
    def info(request: Request):
        return local_only(request) or lan.info()

    @r.post("/rotate")
    def rotate(request: Request):
        if (denied := local_only(request)):
            return denied
        lan.rotate()
        return lan.info()

    @r.get("/qr.svg")
    def qr(request: Request):
        if (denied := local_only(request)):
            return denied
        link = lan.info()["link"]
        if not link:
            return JSONResponse({"detail": "No local network address found"}, status_code=404)
        buf = io.BytesIO()
        segno.make(link, error="m").save(buf, kind="svg", scale=8, border=2, xmldecl=False, svgns=True, nl=False)
        return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @r.post("/enter", status_code=204)
    def enter(body: EnterBody, request: Request):
        if not lan.enabled and not is_loopback(request.client.host if request.client else None):
            return JSONResponse({"detail": "lan_disabled"}, status_code=403)
        try:
            value = lan.exchange(body.token)
        except TooManyAttempts:
            return JSONResponse({"detail": "Too many attempts"}, status_code=429)
        if value is None:
            return JSONResponse({"detail": "lan_token_invalid"}, status_code=401)
        lan.note_phone(request.client.host if request.client else None)  # token accepted: the phone is connected
        resp = Response(status_code=204)
        resp.set_cookie(COOKIE, value, max_age=180 * 24 * 3600, httponly=True, samesite="lax", path="/")
        return resp

    return r
