"""Decode any audio or video file to 16 kHz mono float samples with the bundled ffmpeg.

faster-whisper decodes files with PyAV, which would add a second, 75 MB copy of FFmpeg (with every video encoder) to the
installer. It accepts a NumPy array too, so the engine decodes here instead and PyAV is not shipped (see `forbid_pyav`).
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import types
from pathlib import Path

from ..domain.errors import EngineFailed
from .ffrun import MediaError, run_ffmpeg
from .media import probe_duration

BYTES_PER_SECOND = 16000 * 2   # temporary 16 kHz mono 16-bit file (about 115 MB per hour)
DISK_MARGIN = 512 * 2**20      # always leave this much free


def decode_pcm(audio: Path, cancel: threading.Event | None = None, sample_rate: int = 16000):
    """Samples in [-1, 1] as a float32 NumPy array. Same conversion as faster-whisper's own decoder (s16 mono, divided by
    32768), run in a cancellable, time-limited ffmpeg process that reads local files only. Raises EngineFailed."""
    import numpy as np
    duration = probe_duration(audio)
    with tempfile.TemporaryDirectory(prefix="oly-pcm-", ignore_cleanup_errors=True) as tmp:
        raw = Path(tmp) / "audio.s16"
        needed = int(duration * BYTES_PER_SECOND * 1.1) + DISK_MARGIN
        try:
            free = shutil.disk_usage(tmp).free
        except OSError:
            free = needed  # cannot tell: let ffmpeg try
        if free < needed:
            raise EngineFailed("disk_full", f"need about {needed // 2**20} MB of temporary space, {free // 2**20} MB free")
        try:
            run_ffmpeg(["-i", str(audio), "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "-c:a", "pcm_s16le", str(raw)],
                       timeout=600 + duration, cancel=cancel)
        except MediaError as e:
            raise EngineFailed("audio_decode_failed", str(e)[-200:]) from e
        return np.fromfile(raw, dtype=np.int16).astype(np.float32) / 32768.0


def forbid_pyav() -> None:
    """faster-whisper imports PyAV at module level only to decode files, which this app never asks it to do. When PyAV is not
    installed (the frozen build), register an `av` placeholder whose use fails loudly instead of failing the import."""
    import importlib.util
    if "av" in sys.modules or importlib.util.find_spec("av") is not None:
        return

    class _Missing(types.ModuleType):
        def __getattr__(self, name: str):
            raise AttributeError("PyAV is not bundled; decode audio with pardeh.adapters.pcm.decode_pcm")

    sys.modules["av"] = _Missing("av")
