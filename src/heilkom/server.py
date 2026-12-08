"""Process entrypoint for the ASGI server."""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.getenv("HEILKOM_HOST", "127.0.0.1")
    port = int(os.getenv("HEILKOM_PORT", "8000"))
    log_level = os.getenv("HEILKOM_LOG_LEVEL", "info").strip().lower()
    uvicorn.run("heilkom.asgi:app", host=host, port=port, log_level=log_level)


if __name__ == "__main__":
    main()
