#!/usr/bin/env bash
# Russian speech output service checks (apps/tts-piper): ruff, mypy, pytest. No voices needed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/apps/tts-piper"

echo "→ uv sync";             uv sync --frozen
echo "→ ruff check";          uv run ruff check .
echo "→ ruff format --check"; uv run ruff format --check .
echo "→ mypy";                uv run mypy tts_piper tests
echo "→ pytest";              uv run pytest -q "$@"
