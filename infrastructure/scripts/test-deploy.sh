#!/usr/bin/env bash
# Rollback of deploy.sh after new migrations, against a fake `docker` (no Docker needed):
# a throwaway git repository with an "old" and a "new" commit (the new one adds a migration),
# a fake Docker that keeps image tags, the database schema and the running backend in files.
#
#   infrastructure/scripts/test-deploy.sh
#
# The new version migrates the database and then does not start. The rollback must end with
# the database from the pre-deploy copy, the previous images and code running, and no
# migration applied to the restored database (the backend migrates at start: RUN_MIGRATIONS).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
fail() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
ok() { printf '  ✓ %s\n' "$*"; }

# --- the fake Docker ---------------------------------------------------------------------------
# State: images/<name> holds the version an image was built from ("old"/"new"), db the schema
# version, running the version of the running backend, log every migration and start.
mkdir -p "$WORK/bin" "$WORK/state/images"
cat >"$WORK/bin/docker" <<'FAKE'
#!/usr/bin/env bash
set -euo pipefail
S="$FAKE_STATE"
img() { echo "$S/images/${1//\//_}"; }
case "$1" in
  info) exit 0 ;;
  image)
    case "$2" in
      inspect) [[ -f "$(img "$3")" ]] ;;
      tag) cp "$(img "$3")" "$(img "$4")" ;;
      *) exit 0 ;;
    esac
    exit $? ;;
  run)  # restore.sh reads the dump through a throwaway container
    for arg in "$@"; do
      [[ "$arg" == *:/restore.dump:ro ]] && cat "${arg%:/restore.dump:ro}"
    done
    exit 0 ;;
  compose) shift ;;
  *) exit 0 ;;
esac
args=" $* "
case "$args" in
  *" version "*) exit 0 ;;
  *" config --images "*) printf 'moloko-backend:local\nmoloko-frontend:local\nvalkey/valkey:9.1.3-alpine\n' ;;
  *" build "*)  # builds what is checked out
    version="$(cat VERSION)"
    echo "$version" >"$(img moloko-backend:local)"
    echo "$version" >"$(img moloko-frontend:local)" ;;
  *" ps --status running -q backup "*) echo backup-container ;;
  *" exec -T backup "*)
    mkdir -p backups/predeploy
    cp "$S/db" backups/predeploy/moloko-1.dump
    echo "backup ok: /backups/predeploy/moloko-1.dump (4 bytes)" ;;
  *" exec -T postgres "*)  # psql or pg_restore, SQL or the dump on stdin
    input="$(cat)"
    case "$args" in
      *pg_restore*) echo "$input" >"$S/restoring" ;;
      *) [[ "$input" != *"RENAME TO"* ]] || mv "$S/restoring" "$S/db" ;;
    esac ;;
  *" exec -T caddy "*) exit 1 ;;
  *" run "*"alembic backend upgrade head "*)
    image="$(cat "$(img moloko-backend:local)")"
    # the old code's alembic does not know the new revision
    [[ "$image" == new || "$(cat "$S/db")" == old ]] || exit 1
    echo "migrate $image" >>"$S/log"
    echo "$image" >"$S/db" ;;
  *" up "*"caddy "*) exit 0 ;;
  *" up "*)
    image="$(cat "$(img moloko-backend:local)")"
    echo "start $image" >>"$S/log"
    # entrypoint.sh: the backend runs `alembic upgrade head` (RUN_MIGRATIONS=true)
    if [[ "$image" == new ]]; then
      [[ "$(cat "$S/db")" == new ]] || echo "migrate new" >>"$S/log"
      echo new >"$S/db"
    fi
    echo "$image" >"$S/running"
    [[ "$image" != new ]] ;;  # the new version is broken: it does not come up
  *" ps --format "*)
    if [[ "$(cat "$S/running" 2>/dev/null)" == old && "$(cat "$S/db")" == old ]]; then
      echo "backend healthy"
    else
      echo "backend unhealthy"
    fi ;;
  *) exit 0 ;;
esac
FAKE
printf '#!/bin/sh\nexit 0\n' >"$WORK/bin/curl"
chmod +x "$WORK/bin/docker" "$WORK/bin/curl"

# --- the repository: "old" is deployed and running, "new" adds a migration ---------------------
repo="$WORK/repo"
mkdir -p "$repo/infrastructure/scripts" "$repo/apps/api/migrations/versions"
cp "$ROOT"/infrastructure/scripts/{deploy,restore,backup-now,init-env}.sh "$repo/infrastructure/scripts/"
cd "$repo"
git init -q -b main
git config user.email test@example.invalid
git config user.name test
printf 'POSTGRES_PASSWORD=x\nSECRET_KEY=x\n' >.env
printf '.env\nbackups/\n' >.gitignore
echo old >VERSION
touch apps/api/migrations/versions/0001_old.py
git add -A && git commit -qm old
old_sha="$(git rev-parse HEAD)"
echo new >VERSION
touch apps/api/migrations/versions/0002_new.py
git add -A && git commit -qm new

echo old >"$WORK/state/images/moloko-backend:local"
echo old >"$WORK/state/images/moloko-frontend:local"
echo old >"$WORK/state/db"
echo old >"$WORK/state/running"

# --- deploy the new version as autodeploy.sh does -----------------------------------------------
printf '\n\033[1m▶ deploy.sh: the new version migrates the database, then does not start\033[0m\n'
if PATH="$WORK/bin:$PATH" FAKE_STATE="$WORK/state" NO_PULL=1 NO_BROWSER=1 ROLLBACK_TO="$old_sha" \
  infrastructure/scripts/deploy.sh >"$WORK/deploy.log" 2>&1 </dev/null; then
  cat "$WORK/deploy.log"; fail "deploy.sh reported success for a version that did not start"
fi
grep -q "migrate new" "$WORK/state/log" || { cat "$WORK/deploy.log"; fail "the new migrations never ran"; }
ok "deploy failed and said so"

state() { cat "$WORK/state/$1"; }
[[ "$(state db)" == old ]] || { cat "$WORK/deploy.log"; fail "database schema after the rollback: $(state db) (want old)"; }
ok "database is the pre-deploy copy"
[[ "$(state running)" == old ]] || { cat "$WORK/deploy.log"; fail "running backend after the rollback: $(state running) (want old)"; }
[[ "$(state images/moloko-backend:local)" == old ]] || fail "moloko-backend:local is not the previous image"
ok "previous images are running"
[[ "$(git rev-parse HEAD)" == "$old_sha" ]] || fail "code after the rollback is not the previous version"
ok "previous code is checked out"
[[ "$(tail -n 1 "$WORK/state/log")" == "start old" ]] \
  || { cat "$WORK/state/log"; fail "something ran after the previous version started"; }
[[ "$(grep -c '^migrate new' "$WORK/state/log")" == 1 ]] \
  || { cat "$WORK/state/log"; fail "the new migrations were applied again after the restore"; }
ok "no migration re-applied to the restored database"
echo "deploy rollback: all good"
