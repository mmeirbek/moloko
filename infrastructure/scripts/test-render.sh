#!/usr/bin/env bash
# Render service checks (apps/render): ruff, mypy, pytest. Tests that run ffmpeg are skipped
# when it is not installed; RENDER_IMAGE=<tag> also renders a short sample in that image.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/apps/render"

echo "→ uv sync";             uv sync --frozen
echo "→ ruff check";          uv run ruff check .
echo "→ ruff format --check"; uv run ruff format --check .
echo "→ mypy";                uv run mypy render_server tests
echo "→ pytest";              uv run pytest -q "$@"
