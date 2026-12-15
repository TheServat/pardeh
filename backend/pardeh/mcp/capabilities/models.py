"""Local models (speech and translation) and the provider model catalogues."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ..registry import Effect, Out, Scope, Strict, capability
from ._common import ItemsOut, page

_ID = r"^[a-z0-9][a-z0-9.\-]{0,63}$"


class ModelArgs(Strict):
    model_id: str = Field(pattern=_ID, description="Id from local_models_list")


class ModelsOut(Out):
    models: list[dict[str, Any]]
    hardware: dict[str, Any]
    disk_free: int | None = None


@capability("local_models_list", title="List local models", scope=Scope.READ, effect=Effect.READ, output=ModelsOut)
def local_models_list(ctx, a):
    """Speech-to-text and translation models Pisheyar can install on this computer: size, licence, whether it fits this hardware, install state."""
    return ctx.svc.pipes.models.list()


@capability("local_model_get", title="Get a local model's state", scope=Scope.READ, effect=Effect.READ, input=ModelArgs)
def local_model_get(ctx, a: ModelArgs):
    """Install state and download progress of one local model."""
    return ctx.svc.pipes.models.get(a.model_id)


def _size(ctx, a: ModelArgs) -> str:
    spec = ctx.svc.pipes.models.spec(a.model_id)
    return f"Download '{spec.name}' (about {spec.size / 1e6:.0f} MB) to this computer"


@capability("local_model_install", title="Install a local model", scope=Scope.MODELS, effect=Effect.COSTLY, input=ModelArgs, idempotent=True,
            long_running=True, confirm=_size)
def local_model_install(ctx, a: ModelArgs):
    """Start downloading a model (large; needs the user's confirmation). Repeating the call joins the running download.
    Follow it with local_model_get."""
    return ctx.svc.pipes.models.install(a.model_id)


@capability("local_model_cancel", title="Cancel a model download", scope=Scope.MODELS, effect=Effect.WRITE, input=ModelArgs, idempotent=True)
def local_model_cancel(ctx, a: ModelArgs):
    """Stop a running model download (partial data is kept for the next try)."""
    return ctx.svc.pipes.models.cancel(a.model_id)


@capability("local_model_remove", title="Remove an installed model", scope=Scope.MODELS, effect=Effect.DESTRUCTIVE, input=ModelArgs,
            confirm=lambda ctx, a: f"Delete the installed model '{a.model_id}' from this computer")
def local_model_remove(ctx, a: ModelArgs):
    """Delete an installed model from this computer. Needs the user's confirmation."""
    ctx.svc.pipes.models.delete(a.model_id)
    return {"removed": a.model_id}


class CatalogArgs(Strict):
    provider: Literal["ollama", "openrouter", "gemini"]
    task: Literal["translate", "polish", "summary", "chapters", "lookup"] | None = None


@capability("provider_models", title="List a provider's models", scope=Scope.READ, effect=Effect.NETWORK, input=CatalogArgs)
def provider_models(ctx, a: CatalogArgs):
    """Models offered by Ollama, OpenRouter or Gemini with prices and recommendations (cached; may contact the provider)."""
    return ctx.svc.discover.models.list(a.provider, a.task)
