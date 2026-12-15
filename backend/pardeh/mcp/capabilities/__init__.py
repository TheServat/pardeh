"""Capability modules. Importing a module registers its tools, resources and prompts in `registry.REGISTRY`.

To add a capability area (for example a feature that arrives with a merged branch): write a module here that uses the
decorators in `..registry`, and add its name to MODULES. Capabilities that depend on an optional engine service declare
`requires="<attribute of the engine>"` and only exist when that service does.
"""
from __future__ import annotations

import importlib

from ..registry import REGISTRY, Registry

MODULES = ("library", "jobs", "subtitles", "translation", "learning", "discover", "models", "settings", "system", "resources", "prompts")


def load_registry() -> Registry:
    for name in MODULES:
        importlib.import_module(f"{__name__}.{name}")
    return REGISTRY
