"""Generate THIRD_PARTY_NOTICES.md and check every licence against the GPL-3.0-or-later policy.

    python scripts/gen_notices.py                      # write THIRD_PARTY_NOTICES.md (tables only)
    python scripts/gen_notices.py --texts --out DIR    # build mode: also embed the licence texts (shipped in installers)
    python scripts/gen_notices.py --check              # only check; exit 1 on a disallowed or unknown licence
    python scripts/gen_notices.py --strict             # missing toolchains (cargo) or unresolvable data are errors

Sources: the Python runtime closure of backend/uv.lock (licences from the installed metadata: run it with the backend
environment, e.g. `uv run --frozen python ../scripts/gen_notices.py`), the production packages of
frontend/package-lock.json, `cargo metadata` of the desktop shell, and the hand-maintained
packaging/notices-manual.md (bundled binaries, models, services, source offer).
Only the standard library is used.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

from packaging.markers import Marker  # a dependency of the backend environment (pip, uv and pydantic-settings pull it in)

ROOT = Path(__file__).resolve().parents[1]
REPO_URL = "https://github.com/TheServat/pardeh"

# SPDX ids that may be combined with a GPL-3.0-or-later program (the Apache-2.0 and MPL-2.0 rows are one-way compatible,
# LGPL/GPL rows must be "or later" or version 3). Anything else needs a reviewed entry in REVIEWED.
ALLOWED = {
    "MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "ISC", "Apache-2.0", "Unlicense", "CC0-1.0", "Zlib", "PSF-2.0",
    "Python-2.0", "MPL-2.0", "BSL-1.0", "OFL-1.1", "CC-BY-4.0", "HPND", "Unicode-3.0", "Unicode-DFS-2016", "BlueOak-1.0.0",
    "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later", "GPL-2.0-or-later", "GPL-3.0-only",
    "GPL-3.0-or-later", "AGPL-3.0-only", "AGPL-3.0-or-later", "NCSA", "Artistic-2.0", "WTFPL", "CC-BY-3.0", "Python-2.0.1", "CDLA-Permissive-2.0", "BSD-1-Clause",
}
# Licence strings found in old package metadata -> SPDX.
NORMALIZE = {
    "mit": "MIT", "mit license": "MIT", "the mit license": "MIT", "mit-0": "MIT-0", "bsd": "BSD-3-Clause",
    "bsd license": "BSD-3-Clause", "bsd-3-clause": "BSD-3-Clause", "bsd 3-clause": "BSD-3-Clause", "new bsd": "BSD-3-Clause",
    "bsd-2-clause": "BSD-2-Clause", "simplified bsd": "BSD-2-Clause", "apache": "Apache-2.0", "apache 2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0", "apache 2": "Apache-2.0", "apache license 2.0": "Apache-2.0", "apache license, version 2.0": "Apache-2.0",
    "apache software license": "Apache-2.0", "apache license": "Apache-2.0", "isc": "ISC", "isc license": "ISC",
    "isc license (iscl)": "ISC", "unlicense": "Unlicense", "the unlicense (unlicense)": "Unlicense", "the unlicense": "Unlicense",
    "mpl-2.0": "MPL-2.0", "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0", "psf": "PSF-2.0", "python software foundation license": "PSF-2.0",
    "psf-2.0": "PSF-2.0", "python-2.0": "Python-2.0", "gpl-3.0": "GPL-3.0-only", "gplv3": "GPL-3.0-only", "gpl-3.0-or-later": "GPL-3.0-or-later",
    "gnu general public license v3 (gplv3)": "GPL-3.0-only", "gnu general public license v3 or later (gplv3+)": "GPL-3.0-or-later",
    "lgpl-2.1": "LGPL-2.1-only", "lgpl-3.0": "LGPL-3.0-only", "gnu lesser general public license v3 (lgplv3)": "LGPL-3.0-only",
    "gnu lesser general public license v3 or later (lgplv3+)": "LGPL-3.0-or-later", "cc0-1.0": "CC0-1.0", "cc0": "CC0-1.0",
    "cc-by-4.0": "CC-BY-4.0", "bsl-1.0": "BSL-1.0", "ofl-1.1": "OFL-1.1", "zlib": "Zlib", "0bsd": "0BSD",
    "dual license": "", "new bsd license": "BSD-3-Clause", "bsd-like": "BSD-3-Clause",
}
# Reviewed by hand: package -> (SPDX expression, why). Used when the metadata is missing or free-form.
REVIEWED: dict[str, tuple[str, str]] = {
    "deno": ("MIT", "PyPI wrapper; the Deno runtime itself is MIT"),
    "bgutil-ytdlp-pot-provider": ("GPL-3.0-only", "yt-dlp plugin, GPL-3.0; compatible with a GPL-3.0-or-later app"),
    "av": ("BSD-3-Clause", "PyAV is BSD-3-Clause; a dependency of faster-whisper that the installers do not ship (its wheels bundle GPL FFmpeg parts); pardeh/adapters/pcm.py decodes audio with the bundled ffmpeg"),
    "certifi": ("MPL-2.0", "CA bundle, MPL-2.0"),
    "yt-dlp-ejs": ("Unlicense", "yt-dlp challenge solver scripts (bundles MIT/ISC npm parts), Unlicense"),
    "pycryptodomex": ("BSD-2-Clause", "BSD-2-Clause with public-domain parts"),
    "typing-extensions": ("PSF-2.0", ""),
    "tqdm": ("MPL-2.0 AND MIT", ""),
    "httpcore": ("BSD-3-Clause", ""),
    "idna": ("BSD-3-Clause", ""),
    "brotli": ("MIT", ""),
    "mutagen": ("GPL-2.0-or-later", "mutagen is GPL-2.0-or-later: allowed together with GPL-3.0-or-later"),
    "chardet": ("LGPL-2.1-or-later", ""),
    "flatbuffers": ("Apache-2.0", ""),
    "sympy": ("BSD-3-Clause", ""),
    "mpmath": ("BSD-3-Clause", ""),
    "packaging": ("Apache-2.0 OR BSD-2-Clause", ""),
    "python-dateutil": ("Apache-2.0 OR BSD-3-Clause", ""),
    "cffi": ("MIT", ""),
}
SKIP_PY = {"pardeh"}


def norm_name(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def normalize_expr(raw: str) -> str:
    raw = " ".join(raw.split())
    key = raw.lower()
    if key in NORMALIZE:
        return NORMALIZE[key]
    return raw


def expr_ok(expr: str) -> bool:
    """True when the SPDX expression can be satisfied with allowed licences only (OR: any, AND: all)."""
    expr = re.sub(r"\s+WITH\s+[\w.\-]+", "", expr)
    def parse_or(s: str) -> bool:
        s = s.strip()
        depth, parts, cur = 0, [], ""
        for tok in re.split(r"(\(|\)|\s+OR\s+|\s+AND\s+)", s):
            if tok == "(":
                depth += 1
            elif tok == ")":
                depth -= 1
            if depth == 0 and re.fullmatch(r"\s+OR\s+", tok or ""):
                parts.append(cur); cur = ""
            else:
                cur += tok
        parts.append(cur)
        if len(parts) > 1:
            return any(parse_and(p) for p in parts)
        return parse_and(parts[0])
    def parse_and(s: str) -> bool:
        s = s.strip()
        depth, parts, cur = 0, [], ""
        for tok in re.split(r"(\(|\)|\s+OR\s+|\s+AND\s+)", s):
            if tok == "(":
                depth += 1
            elif tok == ")":
                depth -= 1
            if depth == 0 and re.fullmatch(r"\s+AND\s+", tok or ""):
                parts.append(cur); cur = ""
            else:
                cur += tok
        parts.append(cur)
        if len(parts) > 1:
            return all(parse_atom(p) for p in parts)
        return parse_atom(parts[0])
    def parse_atom(s: str) -> bool:
        s = s.strip()
        if s.startswith("(") and s.endswith(")"):
            return parse_or(s[1:-1])
        return s in ALLOWED
    return parse_or(expr)


class Item:
    def __init__(self, eco: str, name: str, version: str, lic: str, home: str = "", note: str = "", texts: list[Path] | None = None) -> None:
        self.eco, self.name, self.version, self.lic, self.home, self.note, self.texts = eco, name, version, lic, home, note, texts or []

    @property
    def ok(self) -> bool:
        return bool(self.lic) and expr_ok(self.lic)


# ---- Python ------------------------------------------------------------------------------------------------------
def applies_here(dep: dict) -> bool:
    """False for a lock dependency whose environment marker excludes this platform (uvloop on Windows, brotlicffi on CPython)."""
    marker = dep.get("marker")
    return True if not marker else Marker(marker).evaluate({"extra": ""})


def py_closure() -> list[str]:
    lock = tomllib.loads((ROOT / "backend" / "uv.lock").read_text("utf-8"))
    pk = {norm_name(p["name"]): p for p in lock["package"]}
    seen: set[str] = set()
    todo = [(norm_name(d["name"]), tuple(d.get("extra", ()))) for d in pk["pardeh"].get("dependencies", []) if applies_here(d)]
    while todo:
        name, extras = todo.pop()
        key = (name, extras)
        if key in seen or name not in pk:
            continue
        seen.add(key)  # type: ignore[arg-type]
        p = pk[name]
        for d in p.get("dependencies", []):
            if not applies_here(d):
                continue
            todo.append((norm_name(d["name"]), tuple(d.get("extra", ()))))
        for ex in extras:
            for d in p.get("optional-dependencies", {}).get(ex, []):
                if not applies_here(d):
                    continue
                todo.append((norm_name(d["name"]), tuple(d.get("extra", ()))))
    return sorted({n for n, _ in seen})  # type: ignore[misc]


def py_license(dist: metadata.Distribution) -> str:
    md = dist.metadata
    expr = md.get("License-Expression")
    if expr:
        return expr.strip()
    cls = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
    cls = [c for c in cls if c.lower() not in ("osi approved", "other/proprietary license")]
    if cls:
        mapped = [normalize_expr(c) for c in cls]
        return " OR ".join(dict.fromkeys(mapped))
    lic = (md.get("License") or "").strip()
    if lic and len(lic) < 80 and "\n" not in lic:
        return normalize_expr(lic)
    return ""


def python_items(strict: bool) -> list[Item]:
    items = []
    for name in py_closure():
        if name in SKIP_PY:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            dist = None
        rev = REVIEWED.get(name)
        lic = rev[0] if rev else (py_license(dist) if dist else "")
        if dist is None and not rev:
            if strict:
                items.append(Item("Python", name, "?", "", note="not installed: run with the backend environment"))
            continue
        lic = normalize_expr(lic)
        texts = []
        if dist is not None:
            for f in dist.files or []:
                if re.search(r"(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$", str(f), re.I) and ".dist-info" in str(f):
                    texts.append(Path(str(dist.locate_file(f))))
        home = (dist.metadata.get("Home-page") or "") if dist else ""
        items.append(Item("Python", name, dist.version if dist else "?", lic, home, rev[1] if rev else "", texts))
    return items


# ---- npm ---------------------------------------------------------------------------------------------------------
def npm_items() -> list[Item]:
    """The packages that end up in the web bundle: the runtime `dependencies` closure of frontend/package.json
    (peer, optional and dev dependencies are build tools and are not shipped)."""
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text("utf-8"))
    pkgs = lock.get("packages", {})

    def resolve(frm: str, name: str) -> str | None:
        base = frm
        while True:  # node resolution: nearest node_modules up the tree
            cand = f"{base}/node_modules/{name}" if base else f"node_modules/{name}"
            if cand in pkgs:
                return cand
            if not base:
                return None
            base = base.rsplit("/node_modules/", 1)[0] if "/node_modules/" in base else ""

    seen: set[str] = set()
    todo = [resolve("", d) for d in pkgs[""].get("dependencies", {})]
    while todo:
        cur = todo.pop()
        if cur is None or cur in seen:
            continue
        seen.add(cur)
        todo += [resolve(cur, d) for d in pkgs[cur].get("dependencies", {})]
    items = []
    for path in sorted(seen):
        p = pkgs[path]
        lic = p.get("license", "")
        if isinstance(lic, dict):
            lic = lic.get("type", "")
        d = ROOT / "frontend" / path
        texts = sorted(d.glob("LICEN[CS]E*")) if d.is_dir() else []
        items.append(Item("npm", path.split("node_modules/")[-1], p.get("version", ""), normalize_expr(str(lic)), p.get("resolved", ""), "", texts))
    return sorted(items, key=lambda i: i.name)


# ---- Rust --------------------------------------------------------------------------------------------------------
def rust_items(strict: bool) -> list[Item]:
    manifest = ROOT / "desktop" / "src-tauri" / "Cargo.toml"
    if not shutil.which("cargo"):
        if strict:
            return [Item("Rust", "cargo", "?", "", note="cargo not found; install the Rust toolchain")]
        print("warning: cargo not found; the Rust section is left out (the installer build includes it)", file=sys.stderr)
        return []
    out = subprocess.run(["cargo", "metadata", "--format-version", "1", "--locked", "--manifest-path", str(manifest)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    meta = json.loads(out)
    pk = {p["id"]: p for p in meta["packages"]}
    nodes = {n["id"]: n for n in meta["resolve"]["nodes"]}
    root = meta["resolve"]["root"]
    seen, todo = set(), [root]
    while todo:  # normal (shipped) dependencies only: build tools and dev crates are not in the installer
        cur = todo.pop()
        for d in nodes[cur]["deps"]:
            if any(k.get("kind") is None for k in d.get("dep_kinds", [])) and d["pkg"] not in seen:
                seen.add(d["pkg"]); todo.append(d["pkg"])
    items = []
    for i in sorted(seen, key=lambda i: pk[i]["name"]):
        p = pk[i]
        lic = (p.get("license") or "").replace("/", " OR ")
        d = Path(p["manifest_path"]).parent
        texts = sorted(d.glob("LICEN[CS]E*")) + sorted(d.glob("COPYING*"))
        if not lic and p.get("license_file"):
            lic = f"see {p['license_file']}"
        items.append(Item("Rust", p["name"], p["version"], normalize_expr(lic), p.get("repository") or "", "", texts))
    return items


# ---- output ------------------------------------------------------------------------------------------------------
HEADER = """# Third-party notices

Pisheyar is free software under the GNU General Public License, version 3 or (at your option) any later version
(see `LICENSE`). **Source offer:** the complete corresponding source code of every release is published at
<{repo}> (one tag per release); the same repository holds the scripts that build the installers. The Pisheyar Hub
(`hub/`) is a separate proprietary network service and is not part of the desktop app or covered by this licence.

This file is generated by `scripts/gen_notices.py` from the lock files; the sections for bundled programs, models and
online services are maintained by hand in `packaging/notices-manual.md`. The installers ship the same file with the full
licence texts appended.
"""


def table(items: list[Item]) -> str:
    rows = ["| Package | Version | Licence |", "|---|---|---|"]
    for i in items:
        flag = "" if i.ok or i.lic == "UNCHECKED" else " **(NOT ALLOWED)**"
        rows.append(f"| {i.name} | {i.version} | {i.lic or 'unknown'}{flag}{(' (' + i.note + ')') if i.note and i.note != 'cargo unavailable' else ''} |")
    return "\n".join(rows)


def render(py: list[Item], npm: list[Item], rust: list[Item], texts: bool) -> str:
    manual = (ROOT / "packaging" / "notices-manual.md").read_text("utf-8")
    parts = [HEADER.format(repo=REPO_URL), "## Bundled programs, models and services (maintained by hand)\n",
             manual.split("\n", 1)[1].lstrip("\n"), "\n## Python packages in the engine\n", table(py),
             "\n## JavaScript packages in the web app\n", table(npm), "\n## Rust crates in the desktop shell\n", table(rust) if rust else "_Generated by the installer build, which has the Rust toolchain (`cargo metadata`); see the notices inside the installer._", ""]
    if texts:
        parts.append("\n## Licence texts\n")
        for i in [*py, *npm, *rust]:
            for t in i.texts:
                try:
                    body = Path(t).read_text("utf-8", errors="replace").strip()
                except OSError:
                    continue
                parts.append(f"\n### {i.name} {i.version} ({Path(t).name})\n\n```text\n{body}\n```\n")
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="folder for THIRD_PARTY_NOTICES.md (default: repository root)")
    ap.add_argument("--texts", action="store_true", help="append the licence texts (installer builds)")
    ap.add_argument("--check", action="store_true", help="only check licences, write nothing")
    ap.add_argument("--strict", action="store_true", help="treat missing toolchains/packages as errors")
    a = ap.parse_args()
    py, npm, rust = python_items(a.strict), npm_items(), rust_items(a.strict)
    bad = [i for i in [*py, *npm, *rust] if not i.ok and i.lic != "UNCHECKED"]
    for i in bad:
        print(f"DISALLOWED or unknown licence: {i.eco} {i.name} {i.version}: {i.lic or 'unknown'} {i.note}", file=sys.stderr)
    if not a.check:
        out = (a.out or ROOT) / "THIRD_PARTY_NOTICES.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(py, npm, rust, a.texts), "utf-8", newline="\n")
        print(f"wrote {out} ({len(py)} Python, {len(npm)} npm, {len(rust)} Rust)")
    else:
        print(f"checked {len(py)} Python, {len(npm)} npm, {len(rust)} Rust packages")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
