#!/usr/bin/env bash
# Renders the Pisheyar brand (brand/mark.svg, brand/cover.html) to PNGs with headless Edge or Chrome
# and installs the app icons in frontend/public. Usage: bash scripts/render_brand.sh [browser-path]
set -euo pipefail
cd "$(dirname "$0")/../brand"
B="${1:-/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe}"
W=$(cygpath -w "$PWD" 2>/dev/null || pwd)
shot() { "$B" --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files "$@" 2>/dev/null; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp mark.svg "$tmp/"
TW=$(cygpath -w "$tmp" 2>/dev/null || echo "$tmp")
for s in 512 192 180 32; do
  printf '<html><body style="margin:0"><img src="mark.svg" style="width:%spx;height:%spx;display:block"></body></html>' "$s" "$s" > "$tmp/r.html"
  shot --default-background-color=00000000 --window-size=$s,$s --screenshot="$W/icon-$s.png" "file:///$TW/r.html"
done
# Maskable: full-bleed background, artwork inside the 80% safe zone.
printf '<html><body style="margin:0;background:#0b0a0f"><img src="mark.svg" style="width:400px;height:400px;display:block;margin:56px"></body></html>' > "$tmp/r.html"
shot --window-size=512,512 --screenshot="$W/icon-maskable-512.png" "file:///$TW/r.html"
shot --window-size=1280,640 --virtual-time-budget=3000 --screenshot="$W/cover.png" "file:///$W/cover.html"
pub=../frontend/public
cp icon-512.png icon-192.png icon-maskable-512.png "$pub/"
cp icon-180.png "$pub/apple-touch-icon.png"; cp icon-32.png "$pub/favicon-32.png"; cp mark.svg "$pub/favicon.svg"
echo "brand rendered and installed"
