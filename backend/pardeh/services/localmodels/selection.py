"""Which installed model an engine should use. Pure functions: easy to test, no I/O."""
from __future__ import annotations

from collections.abc import Collection

from ...domain.errors import ModelMissing
from . import catalog
from .hardware import Hardware

AUTO = "auto"
FAST_PERSIAN_MODEL = "tinyasr-en-fa"  # default for Persian: light (35 MB, ~140 MB RAM), fast, true word times
PERSIAN_MODEL = "nava-fa"             # optional: more accurate on conversational Persian, but needs a strong machine
# Multilingual speech models, best first. The small one is the fallback for machines that cannot run the turbo model.
GENERIC_STT = ("whisper-large-v3-turbo", "whisper-small")
DEFAULT_TRANSLATE = "translategemma-4b"
WEAK_RAM_MB = 6000  # below this a Whisper model is too heavy for comfortable use; tinyasr is preferred


def is_weak(hw: Hardware) -> bool:
    """Little memory, or an x86 CPU without AVX2 (the speed of Whisper's int8 kernels depends on it; tinyasr has fallbacks)."""
    return (hw.ram_mb != 0 and hw.ram_mb < WEAK_RAM_MB) or hw.avx2 is False


def generic_installed(installed: Collection[str]) -> str | None:
    return next((m for m in GENERIC_STT if m in installed), None)


def explicit_stt(setting: str, installed: Collection[str]) -> str:
    """The user pinned a model (old names like "large-v3-turbo" still work). Missing -> ModelMissing for that id."""
    spec = catalog.get(setting)
    if spec is None or spec.role != "stt":
        raise ModelMissing(GENERIC_STT[0])  # an unknown name cannot be fetched; offer the default model instead
    if spec.id not in installed:
        raise ModelMissing(spec.id)
    return spec.id


def auto_stt(language: str | None, installed: Collection[str], recommended_generic: str = GENERIC_STT[0], weak: bool = False) -> str:
    """Automatic choice from what is installed (nothing is ever downloaded here).

    Persian: tinyasr whenever it is installed. Nava is chosen only by pinning it in Settings; in automatic mode it is a fallback
    solely for an existing install without tinyasr (so nothing breaks before tinyasr is installed), then a Whisper.
    English: the best Whisper (more accurate), but on a weak machine tinyasr first. Unknown language (None): the caller
    detects it with the Whisper returned here and asks again; with no Whisper (or on a weak machine) tinyasr picks the
    language per sentence from Persian and English, and Nava alone is still used (it was installed for a reason).
    """
    tiny = FAST_PERSIAN_MODEL in installed
    nava = PERSIAN_MODEL in installed
    generic = generic_installed(installed)
    if language == "fa":
        for choice in (FAST_PERSIAN_MODEL if tiny else None, PERSIAN_MODEL if nava else None, generic):
            if choice:
                return choice
        raise ModelMissing(FAST_PERSIAN_MODEL)  # nothing installed that can transcribe Persian: offer the light default
    if language == "en":
        if weak and tiny:
            return FAST_PERSIAN_MODEL
        if generic:
            return generic
        if tiny:
            return FAST_PERSIAN_MODEL
        raise ModelMissing(recommended_generic)  # Nava is Persian-only
    # unknown language
    if weak and tiny:
        return FAST_PERSIAN_MODEL
    for choice in (generic, FAST_PERSIAN_MODEL if tiny else None, PERSIAN_MODEL if nava else None):
        if choice:
            return choice
    raise ModelMissing(recommended_generic)
