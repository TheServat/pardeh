"""Speech-to-text engines behind one interface."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, Protocol

from ..domain.errors import Cancelled, ModelMissing
from ..domain.subtitles import Cue, Word, segment_words
from ..services.localmodels import selection
from ..services.localmodels.hardware import Hardware, detect
from .pcm import decode_pcm, forbid_pyav
from .tinyasr import MODEL_ID as TINYASR, SUPPORTED_LANGS, TinyasrEngine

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


class ModelSource(Protocol):
    """What the engine needs from the model manager (kept as a protocol so tests can pass a fake)."""
    def path_of(self, model_id: str) -> Path | None: ...
    def installed_ids(self) -> list[str]: ...


SAMPLE_RATE = 16000
DETECT_SECONDS = 90  # language detection looks at the speech inside the first minute and a half


def is_tail_hallucination(seg) -> bool:
    """Nava was fine-tuned without timestamp tokens, so after its first decode of a window faster-whisper decodes the few
    leftover tenths of a second again and the model invents a short phrase (measured on FLEURS: 0.1-0.5 s fragments with
    avg log-probability about -1.0, against -0.02 to -0.13 for real speech). Short, low-confidence fragments are dropped."""
    return seg.end - seg.start < 2.0 and seg.avg_logprob < -0.8


class FasterWhisperEngine:
    """faster-whisper on models installed through the model manager. It never downloads anything itself.

    `model` is "auto" or a catalogue id. Auto uses Nava for Persian audio when it is installed and the best installed
    multilingual Whisper otherwise; the language is detected with that Whisper first when it is not known.
    """

    def __init__(self, model: str, device: str, compute_type: str, models: ModelSource) -> None:
        self.model_setting, self.device, self.compute_type, self.models = model, device, compute_type, models
        self._loaded: tuple[str, object] | None = None  # one model in memory at a time (weak machines)
        self._lock = threading.Lock()

    def _load(self, model_id: str):
        with self._lock:
            if self._loaded is not None and self._loaded[0] == model_id:
                return self._loaded[1]
            folder = self.models.path_of(model_id)
            if folder is None:
                raise ModelMissing(model_id)
            self._loaded = None  # free the previous model before loading the next
            forbid_pyav()
            from faster_whisper import WhisperModel
            import ctranslate2
            _register_cuda_dlls()
            device = self.device
            if device == "auto":
                device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            compute = self.compute_type if device == "cuda" or self.compute_type.startswith("int8") else "int8"
            try:
                model = WhisperModel(str(folder), device=device, compute_type=compute)
                if device == "cuda":
                    self._warmup(model)
            except Exception:
                if self.device != "auto":
                    raise
                # Auto mode: CUDA libraries missing or too little VRAM -> fall back to CPU.
                model = WhisperModel(str(folder), device="cpu", compute_type="int8")
            self._loaded = (model_id, model)
            return model

    @staticmethod
    def _warmup(model) -> None:
        import numpy as np
        segs, _ = model.transcribe(np.zeros(16000, dtype="float32"))
        list(segs)

    def _choose(self, audio, language: str | None) -> tuple[str, str | None]:
        """(model id, language to force or None). Detects the language with a multilingual model when it is unknown.
        Only the models this engine runs are considered (the router handles tinyasr)."""
        installed = [m for m in self.models.installed_ids() if m != TINYASR]
        if self.model_setting != selection.AUTO:
            model_id = selection.explicit_stt(self.model_setting, installed)
            return model_id, "fa" if model_id == selection.PERSIAN_MODEL else language
        model_id = selection.auto_stt(language, installed)
        if language is None and model_id != selection.PERSIAN_MODEL:
            language = self._detect(self._load(model_id), audio)
            if language == "fa" and selection.PERSIAN_MODEL in installed:
                model_id = selection.PERSIAN_MODEL
        return model_id, "fa" if model_id == selection.PERSIAN_MODEL else language

    @staticmethod
    def _detect(model, audio) -> str:
        lang, _prob, _all = model.detect_language(audio[: SAMPLE_RATE * DETECT_SECONDS], vad_filter=True)
        return lang

    def detect(self, audio: Path, model_id: str) -> str:
        """Language of the speech (first minute and a half) with an installed multilingual model."""
        return self._detect(self._load(model_id), decode_pcm(audio, sample_rate=SAMPLE_RATE))

    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event,
                   model_id: str | None = None) -> list[Cue]:
        return self.transcribe_with_language(audio, language, progress, cancel, model_id)[0]

    def transcribe_with_language(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event,
                                 model_id: str | None = None) -> tuple[list[Cue], str | None]:
        """Cues and the spoken language (forced, or detected by Whisper). `model_id` (chosen by the router) skips the choice
        here; a pinned Nava still transcribes as Persian."""
        samples = decode_pcm(audio, cancel, SAMPLE_RATE)  # decoded once: detection and decoding share it
        if model_id is None:
            model_id, language = self._choose(samples, language)
        elif model_id == selection.PERSIAN_MODEL:
            language = "fa"
        model = self._load(model_id)
        words, detected = self._run(model, samples, language, progress, cancel, vad=True, persian=model_id == selection.PERSIAN_MODEL)
        if not words:  # VAD can swallow singing / music-heavy speech: retry once without it
            words, detected = self._run(model, samples, language, progress, cancel, vad=False, persian=model_id == selection.PERSIAN_MODEL)
        return segment_words(words), language or detected

    @staticmethod
    def _run(model, audio, language: str | None, progress: ProgressCb, cancel: threading.Event, vad: bool, persian: bool = False) -> tuple[list[Word], str | None]:
        segments, info = model.transcribe(audio, language=language, vad_filter=vad, word_timestamps=True,
                                          vad_parameters={"min_silence_duration_ms": 500}, condition_on_previous_text=False)
        words: list[Word] = []
        total = max(info.duration, 1.0)
        for seg in segments:
            if cancel.is_set():
                raise Cancelled()
            if persian and words and is_tail_hallucination(seg):
                continue
            words += [Word(w.start, w.end, w.word) for w in seg.words or []]
            progress(min(seg.end / total, 1.0), "transcribing")
        return words, getattr(info, "language", None)


class ParakeetEngine:
    """Placeholder: NVIDIA Parakeet TDT 0.6B v3 via sherpa-onnx is not wired up yet (see README)."""

    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> list[Cue]:
        raise NotImplementedError("The Parakeet engine is not implemented yet; use faster-whisper.")


class SttRouter:
    """The engine the app uses: sends each job to faster-whisper (Whisper, Nava) or to the tinyasr helper.

    Settings `stt_model`: a catalogue id runs that model; "auto" picks from what is installed (selection.auto_stt): Persian
    with tinyasr, English with Whisper (tinyasr instead on a weak machine or when no Whisper is installed). Without tinyasr
    installed everything behaves as before. One tinyasr process per job; Whisper models stay loaded one at a time.
    """

    def __init__(self, model: str, device: str, compute_type: str, models: ModelSource,
                 hardware: Callable[[], Hardware] = detect, tiny: TinyasrEngine | None = None) -> None:
        self.model_setting, self.models, self._hardware = model, models, hardware
        self.whisper = FasterWhisperEngine(model, device, compute_type, models)
        self.tiny = tiny or TinyasrEngine(lambda: models.path_of(TINYASR))

    def plan(self, audio: Path, language: str | None) -> tuple[str, str | None]:
        """(engine, language): "tinyasr" or "whisper". Detects the language with a Whisper when it matters (auto mode only)."""
        installed = self.models.installed_ids()
        if self.model_setting != selection.AUTO:
            return ("tinyasr" if selection.explicit_stt(self.model_setting, installed) == TINYASR else "whisper"), language
        if TINYASR not in installed:
            return "whisper", language
        weak = selection.is_weak(self._hardware())
        model_id = selection.auto_stt(language, installed, weak=weak)
        if language is None and model_id in selection.GENERIC_STT:
            language = self.whisper.detect(audio, model_id)  # tinyasr knows only Persian and English: a Whisper tells the language first
            model_id = selection.auto_stt(language, installed, weak=weak)
        return ("tinyasr" if model_id == TINYASR else "whisper"), language

    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> list[Cue]:
        return self.transcribe_with_language(audio, language, progress, cancel)[0]

    def transcribe_with_language(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> tuple[list[Cue], str | None]:
        """Cues plus the language that was actually spoken, so the caller files them under the right track."""
        engine, language = self.plan(audio, language)
        if engine == "tinyasr":
            return self.tiny.transcribe_with_language(audio, language if language in SUPPORTED_LANGS else None, progress, cancel)
        return self.whisper.transcribe_with_language(audio, language, progress, cancel)


def create_engine(name: str, model: str, device: str, compute: str, models: ModelSource) -> SttEngine:
    if name == "faster-whisper":
        return SttRouter(model, device, compute, models)
    if name == "parakeet":
        return ParakeetEngine()
    raise ValueError(f"Unknown STT engine {name}")
