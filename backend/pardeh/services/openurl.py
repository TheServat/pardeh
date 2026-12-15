"""Which web addresses the engine opens in the system browser for the desktop webview (it cannot open new windows itself).

The caller is already limited to the desktop shell on loopback. On top of that only https addresses are opened, and only
when the host is one the app links to by itself (model pages, licences, the project site) or the address is the source URL
of a video in the library (those come from yt-dlp and can be any site, but they are the user's own library entries).
No credentials in the URL, no control characters, bounded length.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from ..domain.errors import Invalid

ALLOWED_HOSTS = frozenset({
    "huggingface.co", "github.com", "ai.google.dev", "pisheyar.com", "www.pisheyar.com",
    "www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be", "support.google.com",
})
MAX_URL = 2000


def check_openable(url: str, is_library_source) -> str:
    """Return the URL when it may be opened, else raise Invalid. `is_library_source(url)` tells whether a video has this source."""
    if not url or len(url) > MAX_URL or any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in url):
        raise Invalid("open_url_refused")
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password or not parts.hostname:
        raise Invalid("open_url_refused")
    if parts.hostname.lower() in ALLOWED_HOSTS or is_library_source(url):
        return url
    raise Invalid("open_url_refused")
