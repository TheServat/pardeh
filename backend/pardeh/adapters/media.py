"""ffprobe / ffmpeg helpers (fixed argv, no shell)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def probe_duration(path: Path) -> float:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, timeout=30, check=True).stdout
        return float(json.loads(out)["format"]["duration"])
    except (subprocess.SubprocessError, KeyError, ValueError, OSError):
        return 0.0


def make_thumbnail(video: Path, out: Path, at: float) -> bool:
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=480:-2", str(out)], capture_output=True, timeout=60, check=True)
        return out.exists()
    except (subprocess.SubprocessError, OSError):
        return False
