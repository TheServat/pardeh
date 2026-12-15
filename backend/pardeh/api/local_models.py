"""HTTP routes of the model manager (validation + delegation). The client names a model id; it never supplies a URL."""
from __future__ import annotations

from fastapi import APIRouter, Path, Request

from ..domain.errors import Invalid
from ..services.lan import is_loopback
from ..services.localmodels.manager import ModelManager

ModelId = Path(pattern=r"^[a-z0-9][a-z0-9.\-]{0,63}$")  # rejects anything that is not a catalogue-style id before lookup


def _local_only(request: Request) -> None:
    """Downloading or deleting gigabytes changes this PC: a phone on the LAN may look but not do it."""
    if not is_loopback(request.client.host if request.client else None):
        raise Invalid("models_local_only")


def build_router(models: ModelManager) -> APIRouter:
    r = APIRouter(prefix="/api/local-models")

    @r.get("")
    def list_models():
        return models.list()

    @r.get("/{model_id}")
    def get_model(model_id: str = ModelId):
        return models.get(model_id)

    @r.post("/{model_id}/install", status_code=202)
    def install(request: Request, model_id: str = ModelId):
        _local_only(request)
        """Starts the download. Idempotent: a second click or tab joins the running one."""
        return models.install(model_id)

    @r.post("/{model_id}/cancel")
    def cancel(request: Request, model_id: str = ModelId):
        _local_only(request)
        return models.cancel(model_id)

    @r.delete("/{model_id}", status_code=204)
    def delete(request: Request, model_id: str = ModelId):
        _local_only(request)
        models.delete(model_id)

    return r
