"""ASGI entry for `uvicorn pardeh.api.factory:app` (used by the dev script)."""
from .app import create_app

app = create_app()
