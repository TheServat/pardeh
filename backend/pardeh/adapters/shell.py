"""Show a file in the system file manager (fixed argv, no shell, path comes from the database only)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def reveal_in_file_manager(path: Path) -> bool:
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{path}"])  # explorer returns 1 even on success: do not wait or check
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
        return True
    except OSError:
        return False
