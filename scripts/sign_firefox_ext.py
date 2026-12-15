"""Sign the Firefox build of the Pisheyar cookies extension on addons.mozilla.org (self-distributed / unlisted channel).

    python scripts/sign_firefox_ext.py

Needs AMO_JWT_ISSUER and AMO_JWT_SECRET, from the environment or from %USERPROFILE%/.oly-secrets/amo.env (outside the
repository; KEY=VALUE lines). Without them the step is skipped cleanly (exit 0): the desktop app then shows the
about:debugging steps instead of opening the signed file. The values are never printed.

The signed file is written to extension/oly-cookies.xpi (git-ignored), inside the folder the installer bundles, where the
engine finds it (services/browserext.py). AMO accepts each version number once: bump extension/manifest.json first.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "extension"
OUT = EXT / "oly-cookies.xpi"
SECRETS_FILE = Path(os.environ.get("USERPROFILE") or Path.home()) / ".oly-secrets" / "amo.env"
KEYS = ("AMO_JWT_ISSUER", "AMO_JWT_SECRET")


def read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        lines = path.read_text("utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def credentials() -> dict[str, str] | None:
    file_values = read_env_file(SECRETS_FILE)
    found = {k: os.environ.get(k) or file_values.get(k, "") for k in KEYS}
    return found if all(found.values()) else None


def main() -> int:
    creds = credentials()
    if creds is None:
        print(f"Firefox signing skipped: set {' and '.join(KEYS)} (environment or {SECRETS_FILE}). "
              "The app will show the manual about:debugging steps for Firefox.")
        return 0
    npx = shutil.which("npx")
    if not npx:
        print("Firefox signing failed: npx (Node.js) not found")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [npx, "--yes", "web-ext", "sign", "--channel=unlisted", "--source-dir", str(EXT), "--artifacts-dir", tmp,
               "--ignore-files", "*.test.mjs", "*.xpi", "web-ext-artifacts",
               "--api-key", creds["AMO_JWT_ISSUER"], "--api-secret", creds["AMO_JWT_SECRET"]]
        # The key and secret are passed to web-ext only; the command is never echoed.
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if result.returncode != 0:
            tail = "\n".join(l for l in (result.stdout + result.stderr).splitlines()[-12:])
            for v in creds.values():
                tail = tail.replace(v, "<redacted>")
            print(f"Firefox signing failed (exit {result.returncode}):\n{tail}")
            return 1
        signed = sorted(Path(tmp).glob("*.xpi"))
        if not signed:
            print("Firefox signing failed: web-ext produced no .xpi")
            return 1
        shutil.copyfile(signed[-1], OUT)
    print(f"Signed Firefox extension written to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
