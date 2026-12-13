"""Speech-to-text engines behind one interface."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, Protocol

from ..domain.errors import Cancelled
from ..domain.subtitles import Cue, Word, segment_words

ProgressCb = Callable[[float, str], None]


class SttEngine(Protocol):
    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> list[Cue]: ...


def _register_cuda_dlls() -> None:
    """Make pip-installed nvidia-* wheels' DLLs discoverable on Windows (optional `cuda` extra)."""
    if os.name != "nt":
        return
    import importlib.util
    for pkg in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(pkg)
        except (ImportError, ValueError):
            continue
        for base in (spec.submodule_search_locations or []) if spec else []:
            for sub in ("bin", "lib"):
                d = Path(base) / sub
                if d.is_dir():
                    os.add_dll_directory(str(d))
                    os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")


class FasterWhisperEngine:
    def __init__(self, model: str, device: str, compute_type: str, models_dir: Path) -> None:
        self.model_name, self.device, self.compute_type, self.models_dir = model, device, compute_type, models_dir
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            from faster_whisper import WhisperModel
            import ctranslate2
            _register_cuda_dlls()
            device = self.device
            if device == "auto":
                device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            compute = self.compute_type if device == "cuda" or self.compute_type.startswith("int8") else "int8"
            try:
                self._model = WhisperModel(self.model_name, device=device, compute_type=compute,
                                           download_root=str(self.models_dir / "whisper"))
                if device == "cuda":
                    self._warmup()
            except Exception:
                if self.device != "auto":
                    raise
                # Auto mode: CUDA libraries missing or too little VRAM -> fall back to CPU.
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8",
                                           download_root=str(self.models_dir / "whisper"))
            return self._model

    def _warmup(self) -> None:
        import numpy as np
        segs, _ = self._model.transcribe(np.zeros(16000, dtype="float32"))
        list(segs)

    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> list[Cue]:
        model = self._load()
        words = self._run(model, audio, language, progress, cancel, vad=True)
        if not words:  # VAD can swallow singing / music-heavy speech: retry once without it
            words = self._run(model, audio, language, progress, cancel, vad=False)
        return segment_words(words)

    @staticmethod
    def _run(model, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event, vad: bool) -> list[Word]:
        segments, info = model.transcribe(str(audio), language=language, vad_filter=vad, word_timestamps=True,
                                          vad_parameters={"min_silence_duration_ms": 500}, condition_on_previous_text=False)
        words: list[Word] = []
        total = max(info.duration, 1.0)
        for seg in segments:
            if cancel.is_set():
                raise Cancelled()
            words += [Word(w.start, w.end, w.word) for w in seg.words or []]
            progress(min(seg.end / total, 1.0), "transcribing")
        return words


class ParakeetEngine:
    """Placeholder: NVIDIA Parakeet TDT 0.6B v3 via sherpa-onnx is not wired up yet (see README)."""

    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> list[Cue]:
        raise NotImplementedError("The Parakeet engine is not implemented yet; use faster-whisper.")


def create_engine(name: str, model: str, device: str, compute: str, models_dir: Path) -> SttEngine:
    if name == "faster-whisper":
        return FasterWhisperEngine(model, device, compute, models_dir)
    if name == "parakeet":
        return ParakeetEngine()
    raise ValueError(f"Unknown STT engine {name}")
