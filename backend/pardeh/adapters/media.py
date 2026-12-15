"""ffprobe / ffmpeg helpers (fixed argv, no shell)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .ffrun import PROTOCOL_WHITELIST, local_inputs_only


def probe_duration(path: Path) -> float:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", *PROTOCOL_WHITELIST, "-show_entries", "format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, timeout=30, check=True).stdout
        return float(json.loads(out)["format"]["duration"])
    except (subprocess.SubprocessError, KeyError, ValueError, OSError):
        return 0.0


def make_thumbnail(video: Path, out: Path, at: float) -> bool:
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["ffmpeg", *local_inputs_only(["-y", "-v", "error", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=480:-2", str(out)])], capture_output=True, timeout=60, check=True)
        return out.exists()
    except (subprocess.SubprocessError, OSError):
        return False


SPRITE_COLS = 10
SPRITE_W, SPRITE_H = 160, 90


def sprite_layout(duration: float, max_frames: int = 100) -> tuple[int, int, int]:
    """(interval seconds, frame count, rows) of a preview sprite for a video of `duration` seconds."""
    interval = max(2, -(-int(duration) // max_frames)) if duration > 0 else 2
    count = max(1, -(-int(duration) // interval)) if duration > 0 else 1
    return interval, count, -(-count // SPRITE_COLS)


def make_sprite(video: Path, out: Path, interval: int, rows: int) -> bool:
    """One JPEG with a SPRITE_COLS x rows grid of frames, one every `interval` seconds (keyframes only: fast)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.jpg")
    # tpad appends up to one row of black frames: ffmpeg 6.x `tile` emits nothing when the stream ends before the
    # grid is full (7.x pads on its own), so a short or sparse video would never get a sprite there.
    vf = (f"fps=1/{interval},scale={SPRITE_W}:{SPRITE_H}:force_original_aspect_ratio=decrease,"
          f"pad={SPRITE_W}:{SPRITE_H}:(ow-iw)/2:(oh-ih)/2,tpad=stop={SPRITE_COLS},tile={SPRITE_COLS}x{rows}")
    try:
        subprocess.run(["ffmpeg", *local_inputs_only(["-y", "-v", "error", "-skip_frame", "nokey", "-i", str(video), "-an", "-vf", vf,
                        "-frames:v", "1", "-q:v", "6", str(tmp)])], capture_output=True, timeout=900, check=True)
        if not tmp.exists():
            return False
        tmp.replace(out)  # atomic: readers never see a half-written file
        return True
    except (subprocess.SubprocessError, OSError):
        tmp.unlink(missing_ok=True)
        return False
