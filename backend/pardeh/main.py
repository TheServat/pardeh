"""Entry point: `python -m pardeh.main`."""
import uvicorn

from .config import load_config
from .api.app import create_app


def main() -> None:
    cfg = load_config()
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port, log_level="info")


if __name__ == "__main__":
    main()
