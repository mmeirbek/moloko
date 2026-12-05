#!/usr/bin/env bash
# The `embed` service: text-embeddings-inference serving the downloaded EMBED_MODEL from the
# embed-models volume, offline. Until `embed-models` has finished the download it waits.
set -euo pipefail

MODEL="${EMBED_MODEL:-BAAI/bge-m3}"
dir="${MODELS_DIR:-/models}/$MODEL"
until [[ -f "$dir/.complete" ]]; do
  echo "embed: waiting for $MODEL (docker compose logs -f embed-models)"
  sleep 15
done
exec text-embeddings-router --json-output \
  --model-id "$dir" \
  --served-model-name "$MODEL" \
  --port "${EMBED_PORT:-8300}" \
  --max-batch-tokens "${EMBED_MAX_BATCH_TOKENS:-2048}" \
  --max-client-batch-size 32 \
  --auto-truncate
