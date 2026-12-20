#!/usr/bin/env bash
# Install or update moloko on the server — one command, safe to run again.
#
#   infrastructure/scripts/deploy.sh
#
# Steps: get the latest `main`, create/complete .env, back up existing data, build the
# images (including PostgreSQL+pgvector, the agents' sandbox and browser), apply database
# migrations, start everything, wait until every service is healthy, then say what (if
# anything) is left to do. If the build, the migrations or the health checks fail, the
# images (and code) that ran before are put back and started again — after new migrations,
# on the database restored from the copy made before the update.
# Options (environment): NO_PULL=1 (keep the current code), NO_BROWSER=1 (skip the
# browser image), NO_BACKUP=1 (skip the backup before an update — not recommended),
# BUILD_CACHE_GB=10 (Docker build cache kept after a deploy; also read from .env),
# ROLLBACK_TO=<commit> (with NO_PULL=1: the version to go back to on failure; autodeploy.sh
# sets it), MIGRATION_TIMEOUT=1800 (seconds the migrations may take).
set -euo pipefail
{  # read to the end before running: a rollback checks out another version of this file

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

say() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
warn() { printf '\033[33m! %s\033[0m\n' "$*"; }
fail() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

for tool in git docker openssl curl; do
  command -v "$tool" >/dev/null || fail "Нужна программа «$tool» (см. docs/deployment.md, раздел 1)."
done
docker compose version >/dev/null 2>&1 || fail "Нужен Docker Compose v2 (docker compose)."
docker info >/dev/null 2>&1 || fail "Docker не запущен или у пользователя нет доступа к нему (sudo usermod -aG docker \$USER, затем перелогиньтесь)."

# --- 1. code ----------------------------------------------------------------------------
old_sha="${ROLLBACK_TO:-}"
if [[ "${NO_PULL:-0}" != "1" ]]; then
  old_sha="$(git rev-parse HEAD)"
  say "Получаю свежую версию (ветка main)"
  if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
    fail "В папке есть изменённые файлы. Сохраните их (git stash) или запустите с NO_PULL=1."
  fi
  git fetch --quiet origin main
  if [[ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]]; then
    git checkout --quiet -B main origin/main
  else
    git merge --quiet --ff-only origin/main
  fi
  echo "Версия: $(git log -1 --format='%h %s')"
fi

# --- 2. settings ---------------------------------------------------------------------------
say "Настройки (.env)"
first_install=0
if [[ ! -e .env ]]; then
  infrastructure/scripts/init-env.sh
  first_install=1
else
  infrastructure/scripts/init-env.sh --add-missing
fi
env_value() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true; }
# Apple refuses a placeholder push contact; the backend then sends the site's https address
# from WEBAUTHN_ORIGINS instead (app/push/webpush.py), so only warn when there is neither.
if [[ ( "$(env_value PUSH_CONTACT)" == *"moloko.invalid"* || -z "$(env_value PUSH_CONTACT)" ) \
  && "$(env_value WEBAUTHN_ORIGINS)" != *"https://"* ]]; then
  warn "PUSH_CONTACT не задан: push-уведомления на iPhone не придут. Впишите в .env: PUSH_CONTACT=mailto:ваш@адрес"
fi
backup_dir="$(env_value BACKUP_DIR)"
if [[ ( -z "$backup_dir" || "$backup_dir" == "./backups" ) && -z "$(env_value OFFSITE_REPOSITORY)$(env_value OFFSITE_DISK)" ]]; then
  warn "Резервные копии лежат на этом же диске. Настройте копии вне ноутбука (docs/deployment.md, раздел 6a)."
fi

# --- 3. backup before an update -------------------------------------------------------------
predeploy_backup=""
if [[ "$first_install" == "0" && "${NO_BACKUP:-0}" != "1" ]] && grep -q . < <(docker compose ps --status running -q backup 2>/dev/null); then
  say "Резервная копия перед обновлением"
  out="$(infrastructure/scripts/backup-now.sh --predeploy)" || fail "Копия не удалась — обновление остановлено (данные не тронуты)."
  echo "$out"
  file="$(sed -n 's|^backup ok: /backups/\([^ ]*\).*|\1|p' <<<"$out")"
  [[ -z "$file" ]] || predeploy_backup="${backup_dir:-./backups}/$file"
fi

# --- rollback: what ran before this deploy -----------------------------------------------------
# The images now tagged :local are the ones running: keep them as :prev. A failure from here on
# puts them back (and the code, when its version is known) and starts them again.
saved=()
for image in $(docker compose --profile '*' config --images 2>/dev/null | grep ':local$' | sort -u); do
  if docker image inspect "$image" >/dev/null 2>&1; then
    docker image tag "$image" "${image%:local}:prev"
    saved+=("$image")
  fi
done
migrated=0
start() {  # start the stack; recreate caddy if its Caddyfile changed
  docker compose up -d --remove-orphans || return 1
  # Speech recognition runs only with the profile `video` now (COMPOSE_PROFILES in .env); `up`
  # leaves a container of a service whose profile is off running, so stop it here.
  local service active
  active="$(docker compose config --services 2>/dev/null || true)"
  for service in stt stt-models; do
    if ! grep -qx "$service" <<<"$active"; then
      docker compose rm -sf "$service" >/dev/null 2>&1 || true
    fi
  done
  # Caddy reads its Caddyfile (a single-file mount, pinned to the old file after `git checkout`)
  # only at start, and compose does not recreate it for a changed file: recreate it here.
  if ! docker compose exec -T caddy cat /etc/caddy/Caddyfile 2>/dev/null | cmp -s - infrastructure/caddy/Caddyfile; then
    echo "Caddyfile изменился — перезапускаю caddy"
    docker compose up -d --force-recreate --no-deps caddy || return 1
  fi
}
wait_healthy() {  # wait_healthy SECONDS — every service healthy and the site answering
  local deadline=$((SECONDS + $1)) states bad
  while true; do
    states="$(docker compose ps --format '{{.Service}} {{.Health}}' 2>/dev/null || true)"
    bad="$(awk '$2 != "healthy" {print $1}' <<<"$states" | tr '\n' ' ')"
    [[ -z "${bad// /}" && -n "$states" ]] && break
    if (( SECONDS > deadline )); then
      docker compose ps
      for service in $bad; do
        echo "--- $service (последние строки журнала) ---"
        docker compose logs --tail 30 "$service" || true
      done
      warn "Не все сервисы поднялись: $bad"
      return 1
    fi
    sleep 5
  done
  docker compose ps --format 'table {{.Service}}\t{{.Status}}'
  curl -fsS "http://127.0.0.1:$port/api/v1/health" >/dev/null || { warn "Сайт не отвечает на 127.0.0.1:$port."; return 1; }
  echo "Сайт отвечает на 127.0.0.1:$port ✓"
}
port="$(env_value HTTP_PORT)"; port="${port:-8080}"
rollback() {  # rollback REASON — put back what ran before, start it, and fail loudly
  local backup_note="Копия базы перед обновлением: ${predeploy_backup:-нет}."
  printf '\033[31m✗ ДЕПЛОЙ НЕ УДАЛСЯ: %s\033[0m\n' "$1" >&2
  if (( ${#saved[@]} == 0 )); then
    fail "$1. Возвращать нечего (первая установка). $backup_note"
  fi
  # Applied migrations stay applied, and the old code does not know the new schema (alembic
  # cannot find the revision): the database goes back to the copy made before this deploy.
  # It is restored before the old images are put back and without starting anything: the new
  # backend runs `alembic upgrade head` at start (RUN_MIGRATIONS) and would migrate it again.
  if [[ "$migrated" == 1 && -n "$old_sha" ]] && ! git diff --quiet "$old_sha" HEAD -- apps/api/migrations/versions; then
    [[ -n "$predeploy_backup" ]] || fail "$1. Новые миграции базы уже применены, а копии перед обновлением нет — сам я не откатываю: старый код не знает новую схему.
  Исправьте и выкатите снова: infrastructure/scripts/deploy.sh"
    say "Откат базы: возвращаю копию перед обновлением ($predeploy_backup)"
    NO_START=1 infrastructure/scripts/restore.sh "$predeploy_backup" <<<RESTORE \
      || fail "$1. Новые миграции базы уже применены, а вернуть копию $predeploy_backup не удалось — нужна ручная помощь (docs/deployment.md, раздел 6)."
    backup_note="База возвращена к копии перед обновлением ($predeploy_backup); данные с новой схемой — в базе …_before_restore."
  fi
  say "Откат: возвращаю прежние образы${old_sha:+ и код ${old_sha:0:7}}"
  for image in "${saved[@]}"; do docker image tag "${image%:local}:prev" "$image"; done
  if [[ -n "$old_sha" ]]; then git checkout --quiet -B main "$old_sha"; fi
  if start && wait_healthy 300; then
    fail "$1. Вернул прежнюю версию${old_sha:+ ${old_sha:0:7}}, она работает. $backup_note"
  fi
  fail "$1. Откат на прежнюю версию тоже не поднялся — нужна ручная помощь: docker compose ps. $backup_note"
}

# --- 4. build -----------------------------------------------------------------------------------
say "Сборка образов (первый раз — несколько минут)"
# A Wi-Fi switch or a registry hiccup breaks a build for a few seconds: try once more.
compose_retry() {
  docker compose "$@" && return 0
  warn "Сборка не удалась — пробую ещё раз через 30 секунд"
  sleep 30
  docker compose "$@"
}
compose_retry build --pull || rollback "образы не собрались"
# The image agents' commands run in (Python + Node.js + git): without it terminal_run fails.
compose_retry --profile sandbox-image build --pull sandbox-image \
  || warn "Образ песочницы не собрался: агенты не смогут выполнять команды (terminal_run). Запустите скрипт ещё раз позже."
if [[ "${NO_BROWSER:-0}" != "1" ]]; then
  compose_retry --profile browser build --pull browser \
    || warn "Образ браузера не собрался: агенты не смогут открывать сайты, PDF — через печать браузера. Запустите скрипт ещё раз позже."
fi

# --- 5. migrations -------------------------------------------------------------------------
# Their own step with their own time limit, before the new backend starts: inside the
# backend's start they would count against its health check and a long one would be killed
# by restarts. All pending migrations run in one transaction (apps/api/migrations/env.py):
# a failed or stopped run leaves the database as it was. The backend's start runs
# `alembic upgrade head` again, which then does nothing (fresh installs, e2e.sh).
say "Миграции базы данных"
docker compose stop backend worker >/dev/null 2>&1 || true  # the old code never sees the new schema
migrate_name="moloko-migrate-$$"
if ! timeout "${MIGRATION_TIMEOUT:-1800}" docker compose run --rm -T --name "$migrate_name" --entrypoint alembic backend upgrade head; then
  docker rm -f "$migrate_name" >/dev/null 2>&1 || true  # a timed-out run: stop it, its transaction rolls back
  rollback "миграции базы не применились (база не изменилась)"
fi
migrated=1

# --- 6. start -------------------------------------------------------------------------------
say "Запуск"
start || rollback "docker compose up не удался"
say "Жду, пока все сервисы станут здоровыми"
wait_healthy 420 || rollback "сервисы не стали здоровыми"

# --- 7. clean up ----------------------------------------------------------------------------
# Prunes are Docker-wide, so they also reach other compose projects on this host: only
# dangling images (no tag, no container) and build cache are removed, which no project needs
# (a build without cache just takes longer). Volumes hold data and are never removed here.
cache_gb="${BUILD_CACHE_GB:-$(env_value BUILD_CACHE_GB)}"
case "$cache_gb" in "" | *[!0-9]*) cache_gb=10 ;; esac
say "Уборка Docker: старые образы и кэш сборки сверх ${cache_gb} ГБ"
docker image prune -f >/dev/null || warn "Не удалось удалить старые образы (docker image prune)."
# First everything not used for a week (-a: also the cache shared between builds and the
# frontend images, which the size cap alone never reached — 31 GB were found), then the cap.
# --max-used-space: current Docker (buildx); --keep-storage: older Docker.
docker builder prune -af --filter until=168h >/dev/null \
  || warn "Не удалось удалить старый кэш сборки (docker builder prune)."
docker builder prune -af --max-used-space "${cache_gb}GB" >/dev/null 2>&1 \
  || docker builder prune -af --keep-storage "${cache_gb}GB" >/dev/null \
  || warn "Не удалось почистить кэш сборки (docker builder prune)."
volumes="$(docker volume ls -q -f dangling=true 2>/dev/null | wc -l || true)"
if (( volumes > 0 )); then
  echo "Томов Docker, которые не использует ни один контейнер: $volumes. Сами они не удаляются."
  echo "  Посмотреть: docker volume ls -f dangling=true"
  echo "  Удалить безымянные: docker volume prune   (именованные тома с данными остаются; с -a удалит и их — осторожно)"
fi

# --- 8. what is left ---------------------------------------------------------------------------
say "Что осталось сделать"
todo=0
owner="$(docker compose exec -T backend python -m app.cli has-owner 2>/dev/null || true)"
if [[ "$owner" == *no* ]]; then
  todo=1
  echo "• Создайте аккаунт владельца (пароль от 12 символов):"
  echo "    docker compose exec backend python -m app.cli create-owner --username <имя> --display-name \"<Ваше имя>\""
fi
if command -v tailscale >/dev/null; then
  if ! grep -q "127.0.0.1:$port" < <(tailscale serve status 2>/dev/null); then
    todo=1
    echo "• Откройте доступ через Tailscale (только в вашей сети):"
    echo "    sudo tailscale serve --bg $port"
  fi
  name="$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)"
  [[ -n "$name" ]] && echo "• Адрес: https://$name"
else
  todo=1
  echo "• Установите Tailscale (docs/deployment.md, раздел 1), затем: sudo tailscale serve --bg $port"
fi
backup_root="${backup_dir:-./backups}"
if [[ -z "$(env_value OFFSITE_REPOSITORY)" && -z "$(env_value OFFSITE_DISK)" ]]; then
  todo=1
  echo "• Копии лежат только на этом ноутбуке. Настройте копии вне ноутбука (облако B2/R2 или внешний диск):"
  echo "    docs/deployment.md, раздел 6a, затем: infrastructure/scripts/offsite-init.sh"
elif [[ ! -f "$backup_root/offsite-last.json" ]]; then
  todo=1
  echo "• Копии вне ноутбука указаны в .env, но ещё ни одной не сделано:"
  echo "    infrastructure/scripts/offsite-init.sh"
fi
stt_status="off"
if grep -qx stt < <(docker compose config --services 2>/dev/null); then
  stt_status="$(docker compose exec -T stt python -c "import json, urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4))['status'])" 2>/dev/null || true)"
fi
case "$stt_status" in
  ready|off) ;;
  missing|loading)
    echo "• Модель для субтитров видео ещё скачивается/загружается (один раз). Ход: docker compose logs -f stt-models"
    echo "  Пока она не готова, субтитры раскладываются по голосу примерно." ;;
  *) warn "Модель для субтитров видео не отвечает (${stt_status:-нет ответа}): docker compose logs stt stt-models" ;;
esac
if docker volume inspect moloko_redis-data >/dev/null 2>&1; then
  echo "• Старый том Redis больше не нужен (теперь Valkey):  docker volume rm moloko_redis-data"
fi
[[ "$todo" == "0" ]] && echo "Всё готово. Откройте moloko на любом своём устройстве в Tailscale."
echo
echo "Сохраните копию .env в надёжном месте (менеджер паролей): без неё не расшифровать ключи и копии вне ноутбука."
exit 0
}
