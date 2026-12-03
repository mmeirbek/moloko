"""python -m render_server — the HTTP API on port RENDER_PORT (default 8100)."""

from __future__ import annotations

import logging
import os

import uvicorn

from render_server.app import create_app


def main() -> None:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    uvicorn.run(
        create_app(),
        host="0.0.0.0",  # noqa: S104 — the container's internal network only
        port=int(os.environ.get("RENDER_PORT", "8100")),
        server_header=False,
        access_log=False,
    )


if __name__ == "__main__":
    main()
