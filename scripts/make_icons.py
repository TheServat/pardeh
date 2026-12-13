"""Generate the PWA icons with the standard library only (no Pillow): `python scripts/make_icons.py`.

Motif: a dark stage with two amber curtain panels parted around a lit centre.
The maskable variant keeps the artwork inside the central safe zone and fills the full square.
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

INK, AMBER, DEEP, GLOW = (11, 10, 15), (240, 162, 74), (150, 92, 30), (255, 226, 170)
OUT = Path(__file__).resolve().parents[1] / "frontend" / "public"


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def pixel(x: float, y: float, safe: float) -> tuple[int, int, int]:
    """x, y in 0..1; `safe` shrinks the artwork towards the centre (maskable icons)."""
    u, v = 0.5 + (x - 0.5) / safe, 0.5 + (y - 0.5) / safe
    if not (0.12 <= u <= 0.88 and 0.1 <= v <= 0.9):
        return INK
    gap = 0.07 + 0.22 * (v - 0.1) / 0.8          # the curtains part wider towards the bottom
    d = abs(u - 0.5)
    if d < gap:                                    # lit stage between the curtains
        return mix(GLOW, INK, min(1.0, (d / gap) ** 2 * 0.9 + (v - 0.1) * 0.5))
    folds = 0.5 + 0.5 * math.sin((u * 26.0) + math.sin(v * 3.0))   # soft vertical folds
    base = mix(DEEP, AMBER, folds)
    return mix(base, INK, 0.35 * (1 - (v - 0.1) / 0.8) * 0.5)       # darker towards the top rail


def png(size: int, safe: float) -> bytes:
    rows = bytearray()
    for j in range(size):
        rows.append(0)
        for i in range(size):
            rows += bytes(pixel((i + 0.5) / size, (j + 0.5) / size, safe))
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, safe in (("icon-192.png", 192, 1.0), ("icon-512.png", 512, 1.0), ("icon-maskable-512.png", 512, 0.8)):
        (OUT / name).write_bytes(png(size, safe))
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()
