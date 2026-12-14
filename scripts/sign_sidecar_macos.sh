#!/usr/bin/env bash
# Sign every Mach-O file in the sidecar folder (hardened runtime) so the app can be notarized.
# Usage: APPLE_SIGNING_IDENTITY="Developer ID Application: ..." scripts/sign_sidecar_macos.sh [folder]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dir="${1:-$root/desktop/src-tauri/binaries/pardeh-backend}"
: "${APPLE_SIGNING_IDENTITY:?set APPLE_SIGNING_IDENTITY}"

find "$dir" -type f -print0 | while IFS= read -r -d '' file; do
  if file -b "$file" | grep -q "Mach-O"; then
    codesign --force --timestamp --options runtime \
      --entitlements "$root/packaging/entitlements.plist" \
      --sign "$APPLE_SIGNING_IDENTITY" "$file"
  fi
done
