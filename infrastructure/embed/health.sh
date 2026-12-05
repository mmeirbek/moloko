#!/usr/bin/env bash
# The `embed` healthcheck: healthy when the model answers on /health, or while embed-models is
# still downloading it (like `stt`, whose /health reports "missing" then). The backend asks
# /health itself and does not use the model before it answers.
set -uo pipefail
curl -fsS -o /dev/null --max-time 4 "http://127.0.0.1:${EMBED_PORT:-8300}/health" && exit 0
[[ -f "${MODELS_DIR:-/models}/${EMBED_MODEL:-BAAI/bge-m3}/.complete" ]] && exit 1
exit 0
