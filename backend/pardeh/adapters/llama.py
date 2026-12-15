"""The built-in offline translator: a bundled `llama-server` (llama.cpp) running a downloaded GGUF model.

Why a separate server process instead of the llama-cpp-python wheel: llama.cpp publishes prebuilt, signed-checksum
binaries for Windows, macOS and Linux (CPU, Vulkan and Metal), while the Python wheel has to be compiled per platform
and per CPU feature set, which breaks PyInstaller builds. A crash or out-of-memory in the model then cannot take the
backend down, and the model memory is returned to the OS when the idle timer stops the process.

Safety: the server listens on 127.0.0.1 only, on a random free port, and is started by us with a fixed argument list
(no shell) and a random per-start `--api-key`, so another program on this computer cannot use the model, and our requests
cannot be answered by an impostor that grabbed the port (the key is checked once at start and sent on every request). Every HTTP call has a timeout. The process is stopped after `idle_s` without requests, at shutdown, and
(Windows, Linux) when the backend process dies.
"""
from __future__ import annotations

import atexit
import logging
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..domain.errors import ModelMissing
from .translators import LANG_NAMES, TranslationError, _LlmTranslator

log = logging.getLogger("pardeh.llama")
BINARY = "llama-server" + (".exe" if sys.platform == "win32" else "")
START_TIMEOUT_S = 180.0   # loading a 2.5 GB model from a slow disk
REQUEST_TIMEOUT = httpx.Timeout(300.0, connect=5.0)
MAX_NEW_TOKENS = 1024
PORT_ATTEMPTS = 3


def find_binary() -> Path | None:
    """OLY_LLAMA_SERVER (dev override), then the bundled copy / PATH (the sidecar puts its `llama` folder on PATH)."""
    override = os.environ.get("OLY_LLAMA_SERVER") or os.environ.get("PARDEH_LLAMA_SERVER")
    found = override or shutil.which(BINARY)
    return Path(found) if found and Path(found).is_file() else None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _bind_to_parent(proc: subprocess.Popen) -> None:
    """Windows: put the child in a kill-on-close job so it dies with the backend even after a crash."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        job = k32.CreateJobObjectW(None, None)

        class Basic(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", wintypes.DWORD), ("c", ctypes.c_size_t),
                        ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

        class Io(ctypes.Structure):
            _fields_ = [("v", ctypes.c_uint64 * 6)]

        class Ext(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", Io), ("pm", ctypes.c_size_t), ("jm", ctypes.c_size_t), ("pk", ctypes.c_size_t), ("pp", ctypes.c_size_t)]

        info = Ext()
        info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        k32.AssignProcessToJobObject(job, int(proc._handle))  # type: ignore[attr-defined]
        proc._job = job  # type: ignore[attr-defined]  # keep the handle alive as long as the process object
    except Exception:  # best effort: the idle timer and shutdown hook still stop it
        log.info("could not attach llama-server to a job object")


@dataclass
class LlamaConfig:
    threads: int = 0       # 0 = let llama.cpp choose (physical cores)
    n_ctx: int = 4096      # the context is shared by all slots; one slot is enough for sequential translation
    gpu_layers: int = 99   # layers offloaded when the build has a GPU backend; harmless on CPU-only builds
    idle_s: float = 600.0


class LlamaRuntime:
    """Owns at most one llama-server process; thread-safe, single flight on start."""

    def __init__(self, cfg: LlamaConfig | None = None, binary: Path | None = None) -> None:
        self.cfg = cfg or LlamaConfig()
        self._binary = binary
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._port = 0
        self.api_key = ""  # random per start; BuiltinTranslator sends it as a bearer token
        self._model: Path | None = None
        self._last = 0.0
        self._timer: threading.Timer | None = None
        self.last_tps = 0.0
        atexit.register(self.stop)

    def ensure(self, model: Path) -> str:
        """Base URL of a running server for `model` (starts or restarts it as needed)."""
        with self._lock:
            if self._proc is not None and self._proc.poll() is None and self._model == model:
                self._touch()
                return f"http://127.0.0.1:{self._port}"
            self.stop()
            binary = self._binary or find_binary()
            if binary is None:
                raise TranslationError("builtin_runtime_missing")
            for attempt in range(PORT_ATTEMPTS):
                # The port is chosen, released and handed to the server: another program may take it in between. The server
                # then exits ("address in use") or an impostor answers; _wait_ready detects both, and a fresh port is tried.
                self._port, self.api_key = _free_port(), secrets.token_urlsafe(24)
                self._spawn(binary, model)
                try:
                    self._wait_ready()
                    break
                except TranslationError as e:
                    self.stop()
                    if attempt == PORT_ATTEMPTS - 1 or str(e) != "builtin_start_failed":
                        raise
                except Exception:
                    self.stop()
                    raise
            self._model = model
            self._touch()
            return f"http://127.0.0.1:{self._port}"

    def _spawn(self, binary: Path, model: Path) -> None:
        cmd = [str(binary), "-m", str(model), "--host", "127.0.0.1", "--port", str(self._port), "-c", str(self.cfg.n_ctx),
               "-np", "1", "-ngl", str(self.cfg.gpu_layers), "--no-webui", "--no-warmup", "--api-key", self.api_key]
        if self.cfg.threads:
            cmd += ["-t", str(self.cfg.threads)]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        kwargs: dict = {}
        if sys.platform.startswith("linux"):
            kwargs["preexec_fn"] = _die_with_parent
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=flags, **kwargs)
        _bind_to_parent(self._proc)

    def _is_ours(self) -> bool:
        """Identity check: our child is alive and the answering server enforces the key we gave it (wrong key refused, right key accepted)."""
        if self._proc is None or self._proc.poll() is not None:
            return False
        base = f"http://127.0.0.1:{self._port}/props"
        try:
            wrong = httpx.get(base, headers={"Authorization": "Bearer wrong"}, timeout=3.0).status_code
            right = httpx.get(base, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=3.0).status_code
        except httpx.HTTPError:
            return False
        return wrong in (401, 403) and right == 200

    def _wait_ready(self) -> None:
        deadline = time.monotonic() + START_TIMEOUT_S
        url = f"http://127.0.0.1:{self._port}/health"
        while time.monotonic() < deadline:
            if self._proc is None or self._proc.poll() is not None:
                raise TranslationError("builtin_start_failed")
            try:
                if httpx.get(url, timeout=2.0).status_code == 200:
                    if self._is_ours():
                        return
                    raise TranslationError("builtin_start_failed")  # something else answers on this port
            except httpx.HTTPError:
                pass  # still loading the model (503) or not listening yet
            time.sleep(0.4)
        raise TranslationError("builtin_start_timeout")

    def _touch(self) -> None:
        self._last = time.monotonic()
        if self._timer is None:
            self._arm()

    def _arm(self) -> None:
        self._timer = threading.Timer(max(self.cfg.idle_s, 1.0), self._idle_check)
        self._timer.daemon = True
        self._timer.start()

    def _idle_check(self) -> None:
        with self._lock:
            self._timer = None
            if self._proc is None:
                return
            if time.monotonic() - self._last >= self.cfg.idle_s:
                log.info("stopping the idle translation model")
                self.stop()
            else:
                self._arm()

    def stop(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            proc, self._proc, self._model = self._proc, None, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def _die_with_parent() -> None:  # pragma: no cover - runs in the forked child on Linux
    import ctypes
    ctypes.CDLL("libc.so.6").prctl(1, 9)  # PR_SET_PDEATHSIG, SIGKILL


# TranslateGemma's own prompt (chat template of google/translategemma-4b-it): the instruction names both languages and
# asks for the translation only. The text follows after two blank lines. The server applies the Gemma chat turn markers.
def translategemma_prompt(text: str, src: str, dst: str) -> str:
    s, d = LANG_NAMES[src].split(" (")[0], LANG_NAMES[dst].split(" (")[0]
    return (f"You are a professional {s} ({src}) to {d} ({dst}) translator. Your goal is to accurately convey the meaning and "
            f"nuances of the original {s} text while adhering to {d} grammar, vocabulary, and cultural sensitivities.\n"
            f"Produce only the {d} translation, without any additional explanations or commentary. "
            f"Please translate the following {s} text into {d}:\n\n\n{text}")


class BuiltinTranslator(_LlmTranslator):
    """Offline translation with TranslateGemma through the bundled llama-server. Never downloads a model itself."""

    def __init__(self, runtime: LlamaRuntime, model_path_of, model_id: str, timeout: httpx.Timeout = REQUEST_TIMEOUT) -> None:
        self.__post_init__()  # usage counter of the shared _LlmTranslator base
        self._runtime, self._path_of, self.model, self._timeout = runtime, model_path_of, model_id, timeout
        self.last_tps = 0.0

    def warm(self) -> None:
        self._base()

    def _base(self) -> str:
        path = self._path_of(self.model)
        if path is None:
            raise ModelMissing(self.model)
        gguf = next(iter(sorted(Path(path).glob("*.gguf"))), None)
        if gguf is None:
            raise ModelMissing(self.model)
        return self._runtime.ensure(gguf)

    def _generate(self, prompt: str, expected_tokens: int = 0) -> str:
        """Raw completion with the Gemma turn markers written out: the server's chat endpoint would wrap our text in the
        model's own translation template a second time (it expects language codes as structured fields), and the model
        then translates the instruction. The server adds the BOS token itself."""
        base = self._base()
        key = getattr(self._runtime, "api_key", "")
        r = httpx.post(base + "/completion", timeout=self._timeout, headers={"Authorization": f"Bearer {key}"} if key else None, json={
            "prompt": f"<start_of_turn>user\n{prompt}<end_of_turn>\n<start_of_turn>model\n", "temperature": 0.0,
            "n_predict": MAX_NEW_TOKENS, "stop": ["<end_of_turn>"], "cache_prompt": True, "stream": False})
        r.raise_for_status()
        data = r.json()
        self.usage.add(data.get("tokens_evaluated"), data.get("tokens_predicted"))
        t = data.get("timings") or {}
        if t.get("predicted_per_second"):
            self.last_tps = float(t["predicted_per_second"])
        return str(data.get("content", "")).strip()

    def _complete(self, system: str, user: str, expected_tokens: int = 0) -> str:
        return self._generate(f"{system}\n\n{user}", expected_tokens)

    def translate(self, lines, before, after, src, dst):
        """One request per batch with the lines separated by newlines; if the model changes the number of lines, each
        line is translated on its own so the output always matches the input one-to-one."""
        flat = [" ".join(x.split()) for x in lines]
        try:
            out = self._generate(translategemma_prompt("\n".join(flat), src, dst), sum(len(x) for x in flat) // 2 + 20 * len(flat))
            parts = [p.strip() for p in out.split("\n") if p.strip()]
            if len(parts) == len(flat):
                return parts
            if len(flat) == 1:
                return [" ".join(parts)]
            return [self._generate(translategemma_prompt(x, src, dst)) if x else "" for x in flat]
        except httpx.HTTPError as e:
            raise TranslationError(f"BuiltinTranslator request failed: {type(e).__name__}") from e
