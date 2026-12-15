"""Print the catalogue entries (size and SHA256 per file) for a Hugging Face repository at an exact commit.

    python scripts/pin_model.py <repo> <40-char revision> <file> [<file> ...]

Large files carry their SHA256 in the Hub's LFS metadata; small files are downloaded and hashed here. Paste the output into
backend/pardeh/services/localmodels/catalog.py, then update docs/models.md and THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.request


def main(argv: list[str]) -> int:
    if len(argv) < 4 or not re.fullmatch(r"[0-9a-f]{40}", argv[2]):
        print(__doc__)
        return 2
    repo, rev, files = argv[1], argv[2], argv[3:]
    with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true", timeout=30) as r:  # noqa: S310
        siblings = {s["rfilename"]: s for s in json.load(r)["siblings"]}
    for name in files:
        s = siblings[name]
        sha = (s.get("lfs") or {}).get("sha256")
        if not sha:
            with urllib.request.urlopen(f"https://huggingface.co/{repo}/resolve/{rev}/{name}", timeout=60) as r:  # noqa: S310
                data = r.read()
            assert len(data) == s["size"], f"{name}: size mismatch"
            sha = hashlib.sha256(data).hexdigest()
        print(f'FileSpec("{name}", {s["size"]}, "{sha}"),')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
