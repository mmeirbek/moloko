#!/usr/bin/env bash
# Deploy every new commit of `main` by itself — but only one that passed CI on GitHub.
#
# Run by cron on the server as the moloko user (owner's request, 2026-11-04), every 2 minutes:
#   */2 * * * * /home/moloko/moloko/infrastructure/scripts/autodeploy.sh >> $HOME/autodeploy.log 2>&1
# Install / remove that line: infrastructure/scripts/autodeploy.sh --install | --uninstall
#
# Each run: no network (github.com or the Docker registry do not resolve) → exit, logged once
# per outage. Fetch origin/main; already deployed → exit quietly. A new commit waits until all
# its GitHub checks are done. A failed check is asked about again every RETRY_GAP for
# CI_FAILED_WINDOW (a flaky check re-run on GitHub turns green); still red after that → the
# commit is skipped (logged). All green → fast-forward to exactly that commit and run
# deploy.sh (backup, build, migrations, health checks; on failure it puts the previous version
# back) with NO_PULL=1, so a commit pushed meanwhile is never deployed unchecked. A failed
# deploy is retried at least RETRY_GAP apart, MAX_FAILURES times; a failure caused by the
# network (DNS, registry, GitHub unreachable) does not count, up to MAX_TRIES runs in all.
# Then the commit is skipped (push a fix, or run deploy.sh by hand).
# Options (environment): AUTODEPLOY_REPO=owner/name (default: from the origin URL).
set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/moloko-autodeploy"
TOKEN_FILE="${AUTODEPLOY_TOKEN_FILE:-$HOME/.config/moloko-autodeploy/github-token}"
MAX_FAILURES=3
MAX_TRIES=10
RETRY_GAP=600  # seconds
CI_FAILED_WINDOW=86400  # seconds
NETWORK_ERRORS='Temporary failure in name resolution|Could not resolve host|no such host|i/o timeout|TLS handshake timeout|connection reset by peer|network is unreachable'
CRON_LINE="*/2 * * * * $ROOT/infrastructure/scripts/autodeploy.sh >> \$HOME/autodeploy.log 2>&1"
mkdir -p "$STATE"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

case "${1:-}" in
  --install)
    # no crontab yet (or only this line): grep finds nothing — not an error
    { crontab -l 2>/dev/null | grep -v 'infrastructure/scripts/autodeploy.sh' || true; echo "$CRON_LINE"; } | crontab -
    echo "Автодеплой включён: каждые 2 минуты, журнал — ~/autodeploy.log"
    exit 0
    ;;
  --uninstall)
    { crontab -l 2>/dev/null | grep -v 'infrastructure/scripts/autodeploy.sh' || true; } | crontab -
    echo "Автодеплой выключен."
    exit 0
    ;;
esac

# One run at a time (a deploy takes minutes; cron starts a new run every 2).
exec 9>"$STATE/lock"
flock -n 9 || exit 0

online() { timeout 15 getent hosts github.com >/dev/null && timeout 15 getent hosts registry-1.docker.io >/dev/null; }
# Wi-Fi switches and outages: say it once when the network goes away and once when it is back.
offline() {
  [[ -e "$STATE/offline" ]] || log "нет сети ($1) — жду, пока вернётся"
  touch "$STATE/offline"
  exit 0
}
online || offline "не находится github.com или registry-1.docker.io"

cd "$ROOT"
fetch_error="$(git fetch --quiet origin main 2>&1)" || offline "git fetch: $(head -n 1 <<<"$fetch_error")"
if [[ -e "$STATE/offline" ]]; then
  log "сеть вернулась"
  rm -f "$STATE/offline"
fi
target="$(git rev-parse origin/main)"
# The last commit deployed successfully. HEAD is not that: it moves before the deploy runs.
# First run of this version: what is checked out was deployed.
[[ -s "$STATE/deployed" ]] || git rev-parse HEAD >"$STATE/deployed"
[[ "$target" == "$(cat "$STATE/deployed")" ]] && exit 0
short="${target:0:7}"
grep -qx "$target" "$STATE/skipped" 2>/dev/null && exit 0

# Failed deploys of this commit so far: "<commit> <failures> <tries> <time of the last try>".
read -r tried_commit failures tries last_try 2>/dev/null <"$STATE/attempts" || true
if [[ "${tried_commit:-}" != "$target" ]]; then
  failures=0 tries=0 last_try=0
fi
(( $(date +%s) - last_try < RETRY_GAP )) && exit 0
# Red CI on this commit: "<commit> <first seen red> <last asked>".
read -r red_commit red_since red_asked 2>/dev/null <"$STATE/ci-failed" || true
if [[ "${red_commit:-}" == "$target" ]]; then
  (( $(date +%s) - red_asked < RETRY_GAP )) && exit 0
else
  red_since="" red_asked=0
fi

repo="${AUTODEPLOY_REPO:-$(git remote get-url origin | sed -E 's#^(https://github.com/|git@github.com:)##; s#\.git$##')}"
# Without a token GitHub allows 60 questions an hour per IP (shared with other devices at home);
# a read-only token in $TOKEN_FILE raises that to 5000. It is never printed or logged.
auth=()
if [[ -s "$TOKEN_FILE" ]]; then
  auth=(-H "Authorization: Bearer $(tr -d '[:space:]' <"$TOKEN_FILE")")
fi
# The commit's GitHub checks: "pending", "failed <names>" or "ok".
verdict="$(curl -fsS --max-time 20 -H 'Accept: application/vnd.github+json' "${auth[@]}" \
  "https://api.github.com/repos/$repo/commits/$target/check-runs?per_page=100" 2>/dev/null | python3 -c '
import json, sys
latest = {}  # a re-run adds a new check run of the same name: only the newest counts
for r in json.load(sys.stdin).get("check_runs", []):
    if r["name"] not in latest or r["id"] > latest[r["name"]]["id"]:
        latest[r["name"]] = r
runs = list(latest.values())
# a cancelled check is usually re-run (by hand or after a timeout): wait, do not skip
if not runs or any(r["status"] != "completed" or r["conclusion"] == "cancelled" for r in runs):
    print("pending")
else:
    bad = [r["name"] for r in runs if r["conclusion"] not in ("success", "skipped", "neutral")]
    print("failed " + ", ".join(bad) if bad else "ok")
' 2>/dev/null)" || {
  # say it once per commit, not every 2 minutes (e.g. while the hourly limit is used up)
  if ! grep -qx "$target" "$STATE/asked-failed" 2>/dev/null; then
    log "$short: GitHub не ответил о проверках (лимит запросов или сеть) — спрошу позже"
    echo "$target" >>"$STATE/asked-failed"
  fi
  exit 0
}

case "$verdict" in
  pending) exit 0 ;;  # CI is still running: next time
  failed*)
    now="$(date +%s)"
    if [[ -z "$red_since" ]]; then
      log "$short: CI не прошёл (${verdict#failed }) — не выкатываю; если проверку перезапустят и она пройдёт, выкачу"
      red_since="$now"
    elif (( now - red_since >= CI_FAILED_WINDOW )); then
      log "$short: CI так и не прошёл за $((CI_FAILED_WINDOW / 3600)) ч (${verdict#failed }) — пропускаю этот коммит"
      echo "$target" >>"$STATE/skipped"
      rm -f "$STATE/ci-failed"
      exit 0
    fi
    echo "$target $red_since $now" >"$STATE/ci-failed"
    exit 0
    ;;
esac
rm -f "$STATE/ci-failed"

retry=""
(( tries > 0 )) && retry=" (попытка $((tries + 1)))"
log "$short: CI зелёный — выкатываю$retry $(git log -1 --format='%s' "$target" | cut -c1-80)"
if ! git merge --quiet --ff-only "$target"; then
  log "$short: не получилось перейти на коммит (изменения на сервере?) — не выкатываю"
  echo "$target" >>"$STATE/skipped"
  exit 0
fi
tries=$((tries + 1))
deploy_log="$HOME/deploy-auto-$short-$tries.log"
if NO_PULL=1 ROLLBACK_TO="$(cat "$STATE/deployed")" "$ROOT/infrastructure/scripts/deploy.sh" >"$deploy_log" 2>&1 </dev/null; then
  log "$short: выкачено ✓ (журнал: $deploy_log)"
  echo "$target" >"$STATE/deployed"
  rm -f "$STATE/attempts"
else
  # HEALTHCHECK_PING_URL (docs/deployment.md, 4b): a failed deploy is reported at once.
  ping_url="$(grep -E '^HEALTHCHECK_PING_URL=' .env 2>/dev/null | tail -1 | cut -d= -f2-)"
  [[ -z "$ping_url" ]] || curl -fsS -o /dev/null --max-time 10 --data-raw "deploy of $short failed, see $deploy_log" "${ping_url%/}/fail" || true
  if online && ! grep -qiE "$NETWORK_ERRORS" "$deploy_log"; then
    failures=$((failures + 1))
    reason="деплой упал ✗ ($failures из $MAX_FAILURES)"
  else
    reason="деплой упал ✗ из-за сети (не считается)"
  fi
  echo "$target $failures $tries $(date +%s)" >"$STATE/attempts"
  why="$(grep -a '✗' "$deploy_log" | tail -n 1 | sed 's/\x1b\[[0-9;]*m//g' || true)"
  [[ -z "$why" ]] || log "$short: $why"
  if (( failures >= MAX_FAILURES || tries >= MAX_TRIES )); then
    log "$short: $reason — смотрите $deploy_log (в конце: вернулась ли прежняя версия). Больше не пробую этот коммит. Исправьте и запушьте, или выкатите вручную: NO_PULL=1 infrastructure/scripts/deploy.sh"
    echo "$target" >>"$STATE/skipped"
    rm -f "$STATE/attempts"
  else
    log "$short: $reason — смотрите $deploy_log; попробую снова через $((RETRY_GAP / 60)) минут"
  fi
fi
# keep the logs small
{ ls -1t "$HOME"/deploy-auto-*.log 2>/dev/null || true; } | tail -n +11 | xargs -r rm -f
[[ -f "$HOME/autodeploy.log" ]] && tail -n 500 "$HOME/autodeploy.log" >"$STATE/log.tmp" && mv "$STATE/log.tmp" "$HOME/autodeploy.log"
exit 0
