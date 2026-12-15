"""Speech to text with tinyasr (Telegram's offline recognizer, GPL-3.0-or-later) through the bundled `oly-tinyasr` helper.

Why a helper process and not a library: the helper is a ~1 MB Rust program built from this repository (engines/tinyasr-cli),
so it needs no Python wheel, and a crash or out-of-memory in the recognizer cannot take the backend down. One process runs
exactly one job; cancelling is killing it.

Safety and failure design:
- The argument list is fixed (no shell); the model files come from the model manager, never from a request.
- One process per job, started only when the job runs. It is killed on cancel, on timeout (no output for STALL_S, or longer
  than a budget derived from the audio length) and, on Windows and Linux, when the backend dies.
- The result is returned only after the helper reported "done". A crash, a timeout or a truncated stream raises
  `EngineFailed` and nothing is returned, so a partial transcript can never be saved as a finished one.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Callable

from ..domain.errors import Cancelled, EngineFailed, ModelMissing
from ..domain.subtitles import Cue, Word, segment_words
from .ffrun import MediaError, run_ffmpeg
from .llama import _bind_to_parent, _die_with_parent
from .media import probe_duration

log = logging.getLogger("pardeh.tinyasr")
ProgressCb = Callable[[float, str], None]

MODEL_ID = "tinyasr-en-fa"
MODEL_FILE, VAD_FILE = "en-fa.tzf", "silero_vad.onnx"
BINARY = "oly-tinyasr" + (".exe" if sys.platform == "win32" else "")
SUPPORTED_LANGS = ("fa", "en")
START_S = 120.0     # model load (a cold disk may take a while) until the first "ready"
STALL_S = 300.0     # no message from the helper for this long: it is stuck
WAV_BYTES_PER_S = 16000 * 2   # the temporary 16 kHz mono 16-bit WAV
DISK_MARGIN = 512 * 2**20     # always leave this much free
BUDGET_BASE_S, BUDGET_PER_AUDIO_S = 300.0, 1.5  # whole run: this plus 1.5 x the audio length (the helper runs at ~0.02 x on a laptop)


def find_binary() -> Path | None:
    """OLY_TINYASR (dev override), then the bundled copy / PATH (the sidecar puts its `tinyasr` folder on PATH)."""
    found = os.environ.get("OLY_TINYASR") or os.environ.get("PARDEH_TINYASR") or shutil.which(BINARY)
    return Path(found) if found and Path(found).is_file() else None


@lru_cache(maxsize=1)
def cpu_features() -> dict:
    """What the helper reports about the CPU ({"avx2": bool, ...}); {} when the helper is missing or does not answer."""
    exe = find_binary()
    if exe is None:
        return {}
    try:
        out = subprocess.run([str(exe), "--cpu"], capture_output=True, text=True, timeout=10, check=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        data = json.loads(out.strip().splitlines()[-1])
        return data if data.get("type") == "cpu" else {}
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return {}


def attach_joined(words: list[dict]) -> list[Word]:
    """Helper words ({"s", "e", "t", "j"}) -> Words. A `j` (join) word is written without a space before it (Chinese
    characters, Khmer syllables), so it is glued to the previous word and extends its time span."""
    out: list[Word] = []
    for w in words:
        text = str(w["t"])
        if not text.strip():
            continue
        start, end = float(w["s"]), float(w["e"])
        if w.get("j") and out:
            out[-1] = replace(out[-1], end=max(out[-1].end, end), text=out[-1].text + text)
        else:
            out.append(Word(start, max(end, start), text))
    return out


@dataclass(frozen=True)
class Transcript:
    words: list[Word]
    langs: list[str]  # language of each segment, in order
    sizes: list[int] | None = None  # words per segment (same order)

    def language(self) -> str | None:
        """The language most words were spoken in (a mixed recording is filed under its main language), None without speech."""
        weight: dict[str, int] = {}
        for i, lang in enumerate(self.langs):
            if lang:
                weight[lang] = weight.get(lang, 0) + (self.sizes[i] if self.sizes else 1)
        return max(weight, key=weight.get) if weight else None

    def cues(self) -> list[Cue]:
        return segment_words(self.words)


class TinyasrEngine:
    """Runs the helper for one audio file. `command` is the argv prefix (default: the bundled binary); tests pass a fake."""

    def __init__(self, model_dir: Callable[[], Path | None], command: list[str] | None = None, threads: int | None = None,
                 start_s: float = START_S, stall_s: float = STALL_S) -> None:
        self._model_dir = model_dir
        self._command = command
        self.threads = threads or max(1, min(4, (os.cpu_count() or 2) // 2))
        self.start_s, self.stall_s = start_s, stall_s

    # ---- public ---------------------------------------------------------
    def transcribe(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> list[Cue]:
        return self.run(audio, language, progress, cancel).cues()

    def transcribe_with_language(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> tuple[list[Cue], str | None]:
        """Cues and the language actually spoken (the model's own per-sentence choice when `language` is unknown)."""
        t = self.run(audio, language, progress, cancel)
        return t.cues(), t.language() or (language if language in SUPPORTED_LANGS else None)

    def run(self, audio: Path, language: str | None, progress: ProgressCb, cancel: threading.Event) -> Transcript:
        folder = self._model_dir()
        if folder is None:
            raise ModelMissing(MODEL_ID)
        argv_prefix = self._command or ([str(b)] if (b := find_binary()) else None)
        if argv_prefix is None:
            raise EngineFailed("engine_missing", "tinyasr")
        lang = language if language in SUPPORTED_LANGS else "auto"  # unknown or other: the model picks per sentence
        with tempfile.TemporaryDirectory(prefix="oly-tinyasr-", ignore_cleanup_errors=True) as tmp:
            wav = Path(tmp) / "audio.wav"
            self._to_wav(audio, wav, cancel)
            if cancel.is_set():
                raise Cancelled()
            argv = [*argv_prefix, "--model", str(folder / MODEL_FILE), "--vad", str(folder / VAD_FILE), "--audio", str(wav),
                    "--lang", lang, "--beam", "4", "--threads", str(self.threads)]
            return self._run_helper(argv, Path(tmp) / "stderr.txt", progress, cancel)

    # ---- steps ----------------------------------------------------------
    @staticmethod
    def _to_wav(audio: Path, wav: Path, cancel: threading.Event) -> None:
        duration = probe_duration(audio)
        # The helper reads one WAV file: 16 kHz mono 16-bit = 32 000 bytes per second (about 115 MB per hour). Check the free
        # space first so a long recording fails at once with a clear reason instead of filling the disk half way.
        needed = int(duration * WAV_BYTES_PER_S * 1.1) + DISK_MARGIN
        try:
            free = shutil.disk_usage(wav.parent).free
        except OSError:
            free = needed  # cannot tell: let ffmpeg try
        if free < needed:
            raise EngineFailed("disk_full", f"need about {needed // 2**20} MB of temporary space, {free // 2**20} MB free")
        try:
            run_ffmpeg(["-i", str(audio), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                       timeout=600 + duration, cancel=cancel)
        except MediaError as e:
            raise EngineFailed("audio_decode_failed", str(e)[-200:]) from e

    def _run_helper(self, argv: list[str], stderr_file: Path, progress: ProgressCb, cancel: threading.Event) -> Transcript:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        kwargs: dict = {"preexec_fn": _die_with_parent} if sys.platform.startswith("linux") else {}
        with stderr_file.open("wb") as err:
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err, creationflags=flags, **kwargs)
        _bind_to_parent(proc)
        lines: queue.Queue[str | None] = queue.Queue()

        def pump() -> None:  # a thread reads the pipe so the main loop can watch cancel and the clock
            assert proc.stdout is not None
            for raw in proc.stdout:
                lines.put(raw.decode("utf-8", errors="replace"))
            lines.put(None)

        threading.Thread(target=pump, daemon=True, name="tinyasr-stdout").start()
        words: list[Word] = []
        langs: list[str] = []
        sizes: list[int] = []
        done = False
        started = last_message = time.monotonic()
        deadline = started + self.start_s  # becomes the real budget once the audio length is known
        try:
            while True:
                if cancel.is_set():
                    raise Cancelled()
                now = time.monotonic()
                if now > deadline:
                    raise EngineFailed("engine_timeout", "tinyasr took too long")
                if now - last_message > self.stall_s:
                    raise EngineFailed("engine_timeout", "tinyasr stopped answering")
                try:
                    line = lines.get(timeout=0.2)
                except queue.Empty:
                    continue
                if line is None:
                    break
                last_message = time.monotonic()
                msg = self._parse(line)
                kind = msg.get("type")
                if kind == "ready":
                    deadline = started + BUDGET_BASE_S + BUDGET_PER_AUDIO_S * float(msg.get("duration", 0))
                    progress(0.0, "transcribing")
                elif kind == "segment":
                    seg = attach_joined(msg.get("words", []))
                    words += seg
                    langs.append(str(msg.get("lang", "")))
                    sizes.append(len(seg))
                elif kind == "progress":
                    total = float(msg.get("duration") or 0)
                    progress(min(float(msg.get("position", 0)) / total, 1.0) if total > 0 else 0.0, "transcribing")
                elif kind == "done":
                    done = True
                elif kind == "error":
                    raise EngineFailed("engine_failed", f"{msg.get('code', 'error')}: {str(msg.get('message', ''))[:200]}")
            code = proc.wait(timeout=10)
        except BaseException:
            self._kill(proc)
            raise
        finally:
            if proc.poll() is None:
                self._kill(proc)
        if code != 0 or not done:
            raise EngineFailed("engine_crashed", f"exit code {code}: {self._last_line(stderr_file)}")
        return Transcript(words, langs, sizes)

    @staticmethod
    def _parse(line: str) -> dict:
        try:
            msg = json.loads(line)
            return msg if isinstance(msg, dict) else {}
        except ValueError:
            return {}  # stray output (a library warning) is ignored; a missing "done" is what marks a failure

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - a killed process always exits
            log.warning("tinyasr helper did not exit after kill")

    @staticmethod
    def _last_line(path: Path) -> str:
        try:
            lines = [ln.strip() for ln in path.read_text("utf-8", errors="replace").splitlines() if ln.strip()]
            return lines[-1][:200] if lines else ""
        except OSError:
            return ""
