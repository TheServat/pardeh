"""Keep secrets out of the logs: the desktop shell opens `/__launch?t=<token>`, and uvicorn's access log would print it.

Every query string is replaced by `?<redacted>` in uvicorn's access and error records (the path is enough to debug).
"""
from __future__ import annotations

import logging
import re

_QUERY = re.compile(r"\?[^\s\"']*")
_TOKEN = re.compile(r"(?i)\b(t|token|key|api_key|password|secret)=[^&\s\"']+")


def redact(text: str) -> str:
    return _TOKEN.sub(r"\1=<redacted>", _QUERY.sub("?<redacted>", text))


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: redact(v) if isinstance(v, str) else v for k, v in record.args.items()}
        return True


def install(*names: str) -> None:
    """Idempotent: attach the filter to the named loggers (default: uvicorn's)."""
    for name in names or ("uvicorn", "uvicorn.access", "uvicorn.error"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, RedactFilter) for f in lg.filters):
            lg.addFilter(RedactFilter())
