#!/usr/bin/env bash
# moloko — install with one command (Linux, Docker):
#
#   curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
#
# What it does: checks Docker, downloads moloko into ~/moloko, writes .env with fresh secrets,
# picks a speech model (video captions, runs with the video profile) that fits this machine's memory, builds and starts everything
# (infrastructure/scripts/deploy.sh), asks for your owner name and password, and prints the
# address. Running it again updates moloko. Nothing is installed outside ~/moloko and Docker.
#
# Options (after `bash -s --` when piping):
#   --dir PATH           install folder (default: ~/moloko, or $MOLOKO_DIR)
#   --ref REF            branch or tag to install (default: main, or $MOLOKO_REF)
#   --stt MODEL          caption speech model: auto | small | medium | large-v3-turbo (default: auto)
#   --tailscale          also open moloko to your Tailscale network (needs sudo)
#   --tts                also install local video voice-over (Kokoro, ~3 GB; no Russian voice)
#   --tts-ru             also install local video voice-over with Russian (Piper, ~1.1 GB)
#   --no-browser         skip the agents' browser image (faster first install)
#   --yes                no questions: create the owner later yourself
set -euo pipefail

REPO_URL="${MOLOKO_REPO_URL:-https://github.com/mmeirbek/moloko.git}"
DIR="${MOLOKO_DIR:-$HOME/moloko}"
REF="${MOLOKO_REF:-main}"
STT="auto"
TAILSCALE=0
TTS=0
TTS_RU=0
NO_BROWSER=0
ASSUME_YES=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="$2"; shift 2 ;;
    --ref) REF="$2"; shift 2 ;;
    --stt) STT="$2"; shift 2 ;;
    --tailscale) TAILSCALE=1; shift ;;
    --tts) TTS=1; shift ;;
    --tts-ru) TTS_RU=1; shift ;;
    --no-browser) NO_BROWSER=1; shift ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    -h|--help) sed -n '2,21p' "$0" 2>/dev/null || true; exit 0 ;;
    *) echo "install.sh: unknown option: $1" >&2; exit 2 ;;
  esac
done

say()  { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
warn() { printf '\033[33m! %s\033[0m\n' "$*"; }
fail() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[[ "$(uname -s)" == "Linux" ]] || fail "moloko runs on a Linux server with Docker (macOS/Windows: use a Linux VM or WSL2)."
[[ "$(id -u)" -ne 0 ]] || fail "Run as your normal user, not root (Docker access comes from the docker group)."

hint() {  # how to install a missing tool on this distro
  if command -v pacman >/dev/null; then echo "sudo pacman -S --needed $1"
  elif command -v apt-get >/dev/null; then echo "sudo apt-get install -y $1"
  elif command -v dnf >/dev/null; then echo "sudo dnf install -y $1"
  else echo "install '$1' with your package manager"; fi
}

say "Checking this machine"
for tool in git curl openssl; do
  command -v "$tool" >/dev/null || fail "'$tool' is missing. Install it: $(hint "$tool")"
done
if ! command -v docker >/dev/null; then
  if command -v pacman >/dev/null; then
    fail "Docker is missing. Install it: sudo pacman -S --needed docker docker-compose docker-buildx && sudo systemctl enable --now docker && sudo usermod -aG docker \$USER  (then log out and in)"
  fi
  fail "Docker is missing. Install it: https://docs.docker.com/engine/install/ then: sudo usermod -aG docker \$USER  (log out and in)"
fi
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is missing. Install it: $(hint docker-compose)"
docker info >/dev/null 2>&1 || fail "Docker is not running or you are not in the docker group: sudo systemctl enable --now docker && sudo usermod -aG docker \$USER  (then log out and in)"

mem_gb=$(( $(awk '/MemTotal/ {print $2}' /proc/meminfo) / 1024 / 1024 ))
cpus=$(nproc)
disk_gb=$(df -Pk "$(dirname "$DIR")" | awk 'NR==2 {print int($4/1024/1024)}')
echo "Memory: ${mem_gb} GB · CPU threads: ${cpus} · free disk: ${disk_gb} GB"
(( mem_gb >= 4 )) || fail "moloko needs at least 4 GB of memory."
(( disk_gb >= 15 )) || warn "Less than 15 GB free: the images and models may not fit."

say "Getting moloko ($REF) into $DIR"
if [[ -d "$DIR/.git" ]]; then
  git -C "$DIR" fetch --quiet origin "$REF"
  if [[ -n "$(git -C "$DIR" status --porcelain --untracked-files=no)" ]]; then
    fail "$DIR has local changes. Save them (git stash) and run again."
  fi
  git -C "$DIR" checkout --quiet -B "$REF" FETCH_HEAD 2>/dev/null || git -C "$DIR" checkout --quiet FETCH_HEAD
else
  git clone --quiet --branch "$REF" "$REPO_URL" "$DIR"
fi
cd "$DIR"
echo "Version: $(git log -1 --format='%h %s')"

first_install=0
if [[ ! -e .env ]]; then
  first_install=1
  infrastructure/scripts/init-env.sh >/dev/null
  echo "Created .env with fresh secrets. Keep a copy of it somewhere safe (a password manager)."
fi

set_env() {  # key value: replace or add a line in .env
  if grep -qE "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
}

if [[ "$first_install" == "1" || "$STT" != "auto" ]]; then
  model="$STT"
  if [[ "$model" == "auto" ]]; then
    if (( mem_gb < 8 )); then model=small; elif (( mem_gb < 14 )); then model=medium; else model=large-v3-turbo; fi
  fi
  case "$model" in
    small) mem=2g ;;
    medium) mem=3g ;;
    large-v3-turbo|large-v3) mem=4g ;;
    *) fail "--stt must be auto, small, medium, large-v3-turbo or large-v3" ;;
  esac
  threads=$(( cpus > 2 ? cpus / 2 : 1 )); (( threads > 6 )) && threads=6
  set_env STT_MODEL "$model"
  set_env STT_MEMORY "$mem"
  set_env STT_CPU_THREADS "$threads"
  set_env STT_CPUS "$threads"
  echo "Caption speech model: $model (memory limit $mem, $threads threads). Change it later: --stt <model>"
fi

if [[ "$TTS_RU" == "1" ]]; then
  set_env COMPOSE_PROFILES tts-ru
  set_env TTS_URL http://tts-ru:8890
  set_env TTS_LOCAL_MODEL piper
  echo "Video voice-over: local Piper service on (Russian and English voices)."
elif [[ "$TTS" == "1" ]]; then
  set_env COMPOSE_PROFILES tts
  set_env TTS_URL http://tts:8880
  set_env TTS_LOCAL_MODEL kokoro
  echo "Video voice-over: local Kokoro service on (English and other languages; Russian uses your provider)."
fi

say "Building and starting (the first time takes 10–20 minutes)"
NO_PULL=1 NO_BROWSER="$NO_BROWSER" infrastructure/scripts/deploy.sh

has_owner="$(docker compose exec -T backend python -m app.cli has-owner 2>/dev/null || true)"
if [[ "$has_owner" == *no* && "$ASSUME_YES" == "0" ]] && { exec 3<>/dev/tty; } 2>/dev/null; then
  say "Your owner account (only you will use this moloko)"
  printf 'Login name: ' >&3; IFS= read -r username <&3
  printf 'Your name (how moloko calls you): ' >&3; IFS= read -r display <&3
  while true; do
    printf 'Password (12+ characters): ' >&3; IFS= read -rs pw1 <&3; printf '\n' >&3
    printf 'Repeat it: ' >&3; IFS= read -rs pw2 <&3; printf '\n' >&3
    [[ "$pw1" == "$pw2" && ${#pw1} -ge 12 ]] && break
    echo "Passwords differ or are shorter than 12 characters, try again." >&3
  done
  printf '%s\n' "$pw1" | docker compose exec -T backend python -m app.cli create-owner \
    --username "$username" --display-name "${display:-$username}" --password-stdin
  unset pw1 pw2
  exec 3>&-
elif [[ "$has_owner" == *no* ]]; then
  echo "Create your owner account:"
  echo "  cd $DIR && docker compose exec backend python -m app.cli create-owner --username <name>"
fi

port="$(grep -E '^HTTP_PORT=' .env | cut -d= -f2-)"; port="${port:-8080}"
if [[ "$TAILSCALE" == "1" ]]; then
  command -v tailscale >/dev/null || fail "Tailscale is not installed: https://tailscale.com/download/linux"
  sudo tailscale serve --bg "$port"
fi

say "Done"
echo "On this machine: http://127.0.0.1:$port"
if command -v tailscale >/dev/null && tailscale serve status 2>/dev/null | grep -q "127.0.0.1:$port"; then
  name="$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)"
  [[ -n "$name" ]] && echo "On your devices (Tailscale): https://$name"
else
  echo "To use it from your phone and laptop, install Tailscale and run this again with --tailscale."
fi
echo "Next: Settings → AI providers (add a key, or a free provider), then Settings → Costs (set a monthly limit)."
echo "Update later: run the same install command again."
