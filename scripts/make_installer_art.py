"""Render the NSIS installer bitmaps (sidebar and header) from the brand icon. Needs Pillow; output is committed.

    python scripts/make_installer_art.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop" / "src-tauri" / "installer"
INK, GLOW, AMBER = (11, 10, 15), (58, 42, 26), (240, 162, 74)


def gradient(size: tuple[int, int]) -> Image.Image:
    """Vertical glow from the brand's warm brown at the top to near-black."""
    w, h = size
    img = Image.new("RGB", size, INK)
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = min(1.0, y / (h * 0.85))
        px.line([(0, y), (w, y)], fill=tuple(round(GLOW[i] + (INK[i] - GLOW[i]) * t) for i in range(3)))
    return img


def main() -> None:
    icon = Image.open(ROOT / "brand" / "icon-512.png").convert("RGBA")
    OUT.mkdir(parents=True, exist_ok=True)

    side = gradient((164, 314))  # NSIS welcome/finish page sidebar
    mark = icon.resize((112, 112), Image.LANCZOS)
    side.paste(mark, (26, 70), mark)
    ImageDraw.Draw(side).rectangle([26, 200, 138, 203], fill=AMBER)
    side.save(OUT / "nsis-sidebar.bmp")

    head = gradient((150, 57))  # NSIS page header
    mark = icon.resize((40, 40), Image.LANCZOS)
    head.paste(mark, (100, 8), mark)
    head.save(OUT / "nsis-header.bmp")


if __name__ == "__main__":
    main()
