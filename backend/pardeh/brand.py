"""Product name and the public links the app may open. One place, so the UI and the desktop shell agree."""
from __future__ import annotations

from typing import Final

NAME: Final = "Pisheyar"
# Fixed set: the open-link endpoint only accepts these keys, never a URL from the client.
LINKS: Final[dict[str, str]] = {
    "site": "https://pisheyar.com",
    "repo": "https://github.com/TheServat/pardeh",
    "releases": "https://github.com/TheServat/pardeh/releases",
}
# Where the app reaches the Pisheyar server, in order. The first is behind Cloudflare; the fallback points straight at the
# server (no Cloudflare), so the app keeps working if Cloudflare is blocked. The fallback serves the app's API only,
# never the website.
SERVERS: Final[tuple[str, ...]] = ("https://pisheyar.com", "https://pisheyar.yaadestan.ir")
