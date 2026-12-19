#!/usr/bin/env bash
# Install Jarvis for this desktop user: environment, models, voice, systemd user services.
#   apps/jarvis/install.sh            install and start
#   apps/jarvis/install.sh --remove   stop and remove the services (data stays)
set -euo pipefail
APP="$(cd "$(dirname "$0")" && pwd)"
DATA="${JARVIS_DATA_DIR:-$HOME/.local/share/moloko-jarvis}"
UNITS="$HOME/.config/systemd/user"
if [[ "${1:-}" == "--remove" ]]; then
  systemctl --user disable --now moloko-jarvis.service moloko-jarvis-voice.service || true
  rm -f "$UNITS/moloko-jarvis.service" "$UNITS/moloko-jarvis-voice.service"
  systemctl --user daemon-reload
  echo "Jarvis removed (data kept in $DATA)."
  exit 0
fi
command -v uv >/dev/null || { echo "Needs uv (https://docs.astral.sh/uv/)."; exit 1; }
(cd "$APP" && uv sync --no-dev -q)
mkdir -p "$DATA/voice" "$DATA/models" "$HOME/.config/moloko-jarvis" "$UNITS"
[[ -f "$DATA/voice/jarvis.wav" ]] || { echo "Put Jarvis's reference voice at $DATA/voice/jarvis.wav (see README)."; exit 1; }
"$APP/.venv/bin/python" -m jarvis.setup_models
if [[ ! -x "$DATA/cul/node_modules/.bin/computer-use-linux" ]]; then
  mkdir -p "$DATA/cul" && (cd "$DATA/cul" && npm install --silent --no-fund --no-audit @avifen/computer-use-linux@0.7.72)
fi
"$APP/.venv/bin/python" -c "import json; from jarvis.claude import desktop_mcp_config as c; from jarvis.config import Config; k=Config(); k.desktop_mcp.write_text(json.dumps(c(str(k.data_dir / 'cul/node_modules/.bin/computer-use-linux'))))"
"$DATA/cul/node_modules/.bin/computer-use-linux" setup >/dev/null || true
systemctl --user enable --now ydotool.service || echo "ydotool is not available: desktop typing will not work."
for unit in moloko-jarvis-voice moloko-jarvis; do
  sed "s|@APP@|$APP|g" "$APP/systemd/$unit.service" > "$UNITS/$unit.service"
done
systemctl --user daemon-reload
systemctl --user enable --now moloko-jarvis-voice.service moloko-jarvis.service
echo "Jarvis is running. Logs: journalctl --user -u moloko-jarvis -f"
