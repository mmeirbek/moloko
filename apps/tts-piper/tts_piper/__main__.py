"""Commands:

python -m tts_piper serve                  the HTTP API (port PIPER_PORT, default 8890)
python -m tts_piper fetch LOCK DIR         download the voices in LOCK into DIR (build time)
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"), format="%(levelname)s %(message)s"
    )
    for noisy in ("httpx", "httpx2"):  # one line per request to Piper otherwise
        logging.getLogger(noisy).setLevel(logging.WARNING)
    command = argv[1] if len(argv) > 1 else "serve"
    if command == "fetch" and len(argv) == 4:
        from tts_piper.fetch import fetch

        for voice_id in fetch(Path(argv[2]), Path(argv[3])):
            print(f"ok {voice_id}")
        return 0
    if command == "serve":
        import uvicorn

        from tts_piper.app import create_app

        uvicorn.run(
            create_app(),
            host=os.environ.get("PIPER_HOST", "0.0.0.0"),  # noqa: S104 — container network only
            port=int(os.environ.get("PIPER_PORT", "8890")),
            server_header=False,
            log_level=os.environ.get("LOG_LEVEL", "info").lower(),
        )
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
