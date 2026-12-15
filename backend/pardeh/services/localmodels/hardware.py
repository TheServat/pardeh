"""What the machine can run: installed RAM and a usable NVIDIA GPU. Used only to recommend models, never to block them."""
from __future__ import annotations

import ctypes
import functools
import logging
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass

log = logging.getLogger("pardeh.models.hw")


@dataclass(frozen=True)
class Hardware:
    ram_mb: int              # total physical memory; 0 = unknown
    gpu_name: str = ""       # empty = no NVIDIA GPU found
    vram_mb: int = 0
    avx2: bool | None = None  # x86 CPU feature the speech helper reports; None = unknown (not x86, or the helper is not installed)

    def as_dict(self) -> dict:
        return asdict(self)


def _ram_mb() -> int:
    try:
        if sys.platform == "win32":
            class Mem(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ave", ctypes.c_ulonglong)]
            m = Mem(); m.length = ctypes.sizeof(Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))  # type: ignore[attr-defined]
            return int(m.total // (1 << 20))
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=3, check=True)
            return int(out.stdout.strip()) // (1 << 20)
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        log.info("could not read installed memory")
    return 0


def _nvidia() -> tuple[str, int]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "", 0
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5, check=True)
        name, mem = [p.strip() for p in out.stdout.splitlines()[0].rsplit(",", 1)]
        return name, int(mem)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return "", 0


@functools.lru_cache(maxsize=1)
def detect() -> Hardware:
    name, vram = _nvidia()
    from ...adapters.tinyasr import cpu_features  # the helper knows the CPU best; imported late (adapters import this package)
    cpu = cpu_features()
    return Hardware(_ram_mb(), name, vram, cpu.get("avx2") if cpu.get("arch") == "x86_64" else None)
