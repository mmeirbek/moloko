#!/usr/bin/env bash
# Keep moloko up on its own (#61). Run by cron every 2 minutes:
#   */2 * * * * /home/moloko/moloko/infrastructure/scripts/watchdog.sh >> $HOME/watchdog.log 2>&1
# Install / remove that line: infrastructure/scripts/watchdog.sh --install | --uninstall
#
# Docker restarts a service that crashes, but not one that hangs: a container stays "unhealthy"
# for ever. Each run:
#   - a service unhealthy on two runs in a row (≈4 minutes) → docker compose restart <service>;
#   - the site not answering on three runs in a row → docker compose up -d (no build, no pull).
# With HEALTHCHECK_PING_URL in .env (healthchecks.io or a compatible service) every run pings
# it: the URL itself when all is well, URL/fail when a service is unhealthy or the site does not
# answer. No ping at all (laptop off, Docker down, watchdog paused) and the service tells you.
# It never builds, pulls, stops or deletes anything. It stays out of the way while a deploy runs
# (the auto-deploy lock) and while the pause file exists (maintenance):
#   touch ~/.local/state/moloko-watchdog/pause   …   rm ~/.local/state/moloko-watchdog/pause
set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"
ROOT="${MOLOKO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}"  # MOLOKO_ROOT: the checkout to watch
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/moloko-watchdog"
DEPLOY_LOCK="${XDG_STATE_HOME:-$HOME/.local/state}/moloko-autodeploy/lock"
CRON_LINE="*/2 * * * * $ROOT/infrastructure/scripts/watchdog.sh >> \$HOME/watchdog.log 2>&1"
mkdir -p "$STATE"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

case "${1:-}" in
  --install)
    { crontab -l 2>/dev/null | grep -v 'infrastructure/scripts/watchdog.sh' || true; echo "$CRON_LINE"; } | crontab -
    echo "Сторож включён: каждые 2 минуты, журнал — ~/watchdog.log"
    exit 0
    ;;
  --uninstall)
    { crontab -l 2>/dev/null | grep -v 'infrastructure/scripts/watchdog.sh' || true; } | crontab -
    echo "Сторож выключен."
    exit 0
    ;;
esac

exec 9>"$STATE/lock"
flock -n 9 || exit 0
[[ -e "$STATE/pause" ]] && exit 0
# a deploy is running: it restarts things itself
if [[ -e "$DEPLOY_LOCK" ]]; then
  exec 8>"$DEPLOY_LOCK"
  flock -n 8 || exit 0
  exec 8>&-
fi

cd "$ROOT"
docker info >/dev/null 2>&1 || exit 0  # Docker itself is down or starting: systemd's job

# --- hung services ---------------------------------------------------------------------------
unhealthy="$(docker compose ps --format '{{.Service}} {{.Health}}' 2>/dev/null | awk '$2 == "unhealthy" {print $1}')"
seen="$STATE/unhealthy"
touch "$seen"
for svc in $unhealthy; do
  if grep -qx "$svc" "$seen"; then
    log "$svc: unhealthy for two checks in a row — restarting"
    docker compose restart "$svc" >/dev/null 2>&1 || log "$svc: restart failed"
  fi
done
printf '%s\n' "$unhealthy" >"$seen"

# --- the site as a whole ---------------------------------------------------------------------
port="$(grep -E '^HTTP_PORT=' .env 2>/dev/null | cut -d= -f2-)"; port="${port:-8080}"
fails_file="$STATE/site-fails"
problem="${unhealthy:+unhealthy: $(tr '\n' ' ' <<<"$unhealthy")}"
if curl -fsS -o /dev/null --max-time 15 "http://127.0.0.1:$port/api/v1/health"; then
  if [[ -s "$fails_file" ]]; then log "site answers again"; fi
  : >"$fails_file"
else
  problem="site not answering${problem:+; $problem}"
  fails=$(( $(cat "$fails_file" 2>/dev/null || echo 0) + 1 ))
  echo "$fails" >"$fails_file"
  if (( fails >= 3 )); then
    log "site not answering for $fails checks — docker compose up -d"
    docker compose up -d >/dev/null 2>&1 || log "docker compose up -d failed"
    : >"$fails_file"
  fi
fi

# --- dead-man ping ------------------------------------------------------------------------------
ping_url="$(grep -E '^HEALTHCHECK_PING_URL=' .env 2>/dev/null | tail -1 | cut -d= -f2-)"
if [[ -n "$ping_url" ]]; then
  if [[ -n "$problem" ]]; then
    curl -fsS -o /dev/null --max-time 10 --retry 2 --data-raw "$problem" "${ping_url%/}/fail" || log "ping failed"
  else
    curl -fsS -o /dev/null --max-time 10 --retry 2 "$ping_url" || log "ping failed"
  fi
fi

[[ -f "$HOME/watchdog.log" ]] && tail -n 500 "$HOME/watchdog.log" >"$STATE/log.tmp" && mv "$STATE/log.tmp" "$HOME/watchdog.log"
exit 0
