"""The capability registry: the single place where MCP tools, resources and prompts are declared.

A capability is a thin adapter over an application service. It declares what it needs (scope), what it can do to the
world (side-effect class), whether it must be confirmed, and its pydantic input and output schemas. The server, the
documentation generator and the tests all read the registry; nothing else lists tools.

Adding a capability: write a function in a module under `capabilities/` and decorate it with `@capability(...)`; list the
module in `capabilities.MODULES` (or let a future branch ship its own module and add one line there).
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Awaitable, Callable, Union

from pydantic import BaseModel, ConfigDict, Field, create_model


class Scope(StrEnum):
    """What a token may do. `read` is implied for every token; the others add to it."""
    READ = "read"
    LEARNING = "learning"          # change vocabulary, known words and reviews
    LIBRARY_WRITE = "library-write"  # add, edit and delete videos, subtitles, tags, playlists, glossaries, summaries
    JOBS = "jobs"                  # start and cancel downloads, transcription, translation and summaries
    MODELS = "models"              # install and remove local models
    SETTINGS = "settings"          # change the allowlisted settings


class Effect(StrEnum):
    """Side-effect class, shown to the user and used for rate limits and confirmation."""
    READ = "read"
    WRITE = "write"              # changes user data, reversible or small
    DESTRUCTIVE = "destructive"  # deletes data that cannot be recovered
    COSTLY = "costly"            # spends money, GPU time or a large download
    NETWORK = "network"          # talks to the internet on the user's behalf


CONFIRMED_EFFECTS = (Effect.DESTRUCTIVE, Effect.COSTLY)
GRANTABLE_SCOPES = tuple(s for s in Scope if s is not Scope.READ)
PRESETS: dict[str, tuple[Scope, ...]] = {
    "read-only": (),
    "learning": (Scope.LEARNING,),
    "assistant": (Scope.LEARNING, Scope.LIBRARY_WRITE, Scope.JOBS),
    "full": GRANTABLE_SCOPES,
}


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Strict(BaseModel):
    """Base of every tool input: unknown arguments are an error (a typo must not silently do something else)."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    """Base of tool outputs: extra fields are kept so adapters can pass service dictionaries through."""
    model_config = ConfigDict(extra="allow")


class ToolOutput(Out):
    ok: bool = True


# Confirmation: a callable may return a human reason when this very call needs confirming, or None.
ConfirmRule = Union[bool, Callable[[Any, Any], "str | None"]]
Handler = Callable[..., Any] | Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class Capability:
    name: str
    title: str
    description: str
    scope: Scope
    effect: Effect
    input: type[BaseModel]
    output: type[BaseModel]
    handler: Handler
    confirm: ConfirmRule = False
    third_party: bool = False  # the result contains text written by others (subtitles, titles): marked as untrusted data
    idempotent: bool = False   # naturally idempotent (same call twice = same state); writes otherwise take an idempotency_key
    requires: str | None = None  # name of an optional service on the engine; the capability exists only when it is present
    long_running: bool = False  # may send progress notifications and may be cancelled by the client

    @property
    def is_async(self) -> bool:
        return inspect.iscoroutinefunction(self.handler)

    @property
    def can_confirm(self) -> bool:
        return self.confirm is not False

    @property
    def read_only(self) -> bool:
        """Reads only: no state of Pisheyar changes (a read-scope network lookup, like a model catalogue, counts)."""
        return self.effect is Effect.READ or (self.effect is Effect.NETWORK and self.scope is Scope.READ)

    @property
    def takes_key(self) -> bool:
        return not self.read_only

    def confirm_reason(self, ctx: Any, args: Any) -> str | None:
        rule = self.confirm
        if callable(rule):
            return rule(ctx, args)
        return f"{self.title} ({self.effect.value})" if rule else None

    def wire_input(self) -> type[BaseModel]:
        """The model the client sees: the declared input plus the optional control fields."""
        extra: dict[str, Any] = {}
        if self.can_confirm:
            extra["confirm_token"] = (str | None, Field(None, max_length=200, description=(
                "Only for the second call of a confirmed action: the confirm_token returned by the first call."
                " Not needed when the client asks you to confirm through its own dialog.")))
        if self.takes_key:
            extra["idempotency_key"] = (str | None, Field(None, min_length=1, max_length=80, description=(
                "Optional. Repeating a call with the same key within ten minutes returns the first result instead of acting again.")))
        if not extra:
            return self.input
        return create_model(self.input.__name__ + "Wire", __base__=self.input, **extra)

    def annotations(self) -> dict[str, Any]:
        return {"title": self.title, "readOnlyHint": self.read_only,
                "destructiveHint": self.effect is Effect.DESTRUCTIVE,
                "idempotentHint": self.idempotent or self.read_only,
                "openWorldHint": self.effect is Effect.NETWORK or self.third_party}


@dataclass(frozen=True)
class ResourceDef:
    """A resource or a resource template (uri contains `{param}`)."""
    uri: str
    name: str
    description: str
    handler: Callable[..., Any]
    scope: Scope = Scope.READ
    mime: str = "application/json"
    third_party: bool = False
    requires: str | None = None

    @property
    def is_template(self) -> bool:
        return "{" in self.uri


@dataclass(frozen=True)
class PromptArg:
    name: str
    description: str
    required: bool = True


@dataclass(frozen=True)
class PromptDef:
    name: str
    title: str
    description: str
    args: tuple[PromptArg, ...]
    handler: Callable[..., str]
    requires: str | None = None


@dataclass
class Registry:
    capabilities: dict[str, Capability] = field(default_factory=dict)
    resources: dict[str, ResourceDef] = field(default_factory=dict)
    prompts: dict[str, PromptDef] = field(default_factory=dict)

    def add(self, cap: Capability) -> Capability:
        if cap.name in self.capabilities:
            raise ValueError(f"duplicate capability {cap.name}")
        if cap.effect in CONFIRMED_EFFECTS and not cap.can_confirm:
            raise ValueError(f"{cap.name}: a {cap.effect.value} capability must declare a confirmation rule")
        if not cap.read_only and cap.scope is Scope.READ:
            raise ValueError(f"{cap.name}: a capability that changes anything needs a scope above read")
        if cap.is_async and cap.takes_key:
            raise ValueError(f"{cap.name}: async capabilities must be read-only (writes run in a worker thread under an idempotency lock)")
        self.capabilities[cap.name] = cap
        return cap

    def add_resource(self, r: ResourceDef) -> None:
        if r.uri in self.resources:
            raise ValueError(f"duplicate resource {r.uri}")
        self.resources[r.uri] = r

    def add_prompt(self, p: PromptDef) -> None:
        if p.name in self.prompts:
            raise ValueError(f"duplicate prompt {p.name}")
        self.prompts[p.name] = p

    def available(self, engine: Any) -> "Registry":
        """The registry restricted to what this engine provides (optional services such as the Hub may be absent)."""
        ok = lambda req: req is None or getattr(engine, req, None) is not None  # noqa: E731
        return Registry({k: c for k, c in self.capabilities.items() if ok(c.requires)},
                        {k: r for k, r in self.resources.items() if ok(r.requires)},
                        {k: p for k, p in self.prompts.items() if ok(p.requires)})


REGISTRY = Registry()


def capability(name: str, *, title: str, scope: Scope, effect: Effect, input: type[BaseModel] = NoArgs,
               output: type[BaseModel] = ToolOutput, confirm: ConfirmRule = False, third_party: bool = False,
               idempotent: bool = False, requires: str | None = None, long_running: bool = False,
               registry: Registry | None = None) -> Callable[[Handler], Handler]:
    """Declare a tool. The decorated function takes (ctx: CallContext, args: input) and returns a dict or a model."""
    def wrap(fn: Handler) -> Handler:
        doc = inspect.cleandoc(fn.__doc__ or "")
        (registry or REGISTRY).add(Capability(name, title, doc, scope, effect, input, output, fn, confirm, third_party,
                                              idempotent, requires, long_running))
        return fn
    return wrap


def resource(uri: str, *, name: str, scope: Scope = Scope.READ, mime: str = "application/json", third_party: bool = False,
             requires: str | None = None, registry: Registry | None = None) -> Callable[[Callable], Callable]:
    def wrap(fn: Callable) -> Callable:
        (registry or REGISTRY).add_resource(ResourceDef(uri, name, inspect.cleandoc(fn.__doc__ or ""), fn, scope, mime, third_party, requires))
        return fn
    return wrap


def prompt(name: str, *, title: str, args: tuple[PromptArg, ...] = (), requires: str | None = None,
           registry: Registry | None = None) -> Callable[[Callable], Callable]:
    def wrap(fn: Callable) -> Callable:
        (registry or REGISTRY).add_prompt(PromptDef(name, title, inspect.cleandoc(fn.__doc__ or ""), args, fn, requires))
        return fn
    return wrap

