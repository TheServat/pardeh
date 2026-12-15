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


class EngineFailed(PardehError):
    """A local engine process (speech recognition helper) crashed, timed out or is not installed. `code` is a stable key for the UI."""
    status = 502

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class ModelMissing(PardehError):
    """A local model the job needs is not installed. The message is `model_missing:<model id>`; the UI offers to install it."""
    status = 409

    def __init__(self, model_id: str) -> None:
        super().__init__(f"model_missing:{model_id}")
        self.model_id = model_id
