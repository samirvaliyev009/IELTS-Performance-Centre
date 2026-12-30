"""Entry point: python -m app.server"""
from __future__ import annotations

import logging
import logging.handlers
import mimetypes

import uvicorn

from .config import HOST, LOG_DIR, PORT


def main() -> None:
    handler = logging.handlers.RotatingFileHandler(LOG_DIR / "server.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler, logging.StreamHandler()])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # some Windows installations map .js to text/plain in the registry, which browsers refuse to run
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    mimetypes.add_type("font/woff2", ".woff2")
    from .main import app

    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_config=None, access_log=False, timeout_graceful_shutdown=10))
    app.state.server = server
    server.run()


if __name__ == "__main__":
    main()
