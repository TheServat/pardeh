"""Domain errors mapped to HTTP responses by the API layer."""


class PardehError(Exception):
    status = 400


class NotFound(PardehError):
    status = 404


class Invalid(PardehError):
    status = 422


class Conflict(PardehError):
    status = 409


class InsufficientSpace(PardehError):
    status = 507


class Cancelled(Exception):
    """Raised inside a running job when it was cancelled."""


class NeedsCookies(PardehError):
    """YouTube demands a signed-in session (bot check). Not retryable; the UI explains how to fix it."""
    status = 403


class Unavailable(PardehError):
    """An upstream service (translation provider) did not answer in time or failed."""
    status = 503
