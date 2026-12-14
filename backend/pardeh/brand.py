"""Product name and the public links the app may open. One place, so the UI and the desktop shell agree."""
from __future__ import annotations

from typing import Final

NAME: Final = "Oly"
# Fixed set: the open-link endpoint only accepts these keys, never a URL from the client.
LINKS: Final[dict[str, str]] = {
    "site": "https://oly.ir",
    "repo": "https://github.com/TheServat/pardeh",
    "releases": "https://github.com/TheServat/pardeh/releases",
}
