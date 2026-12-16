#!/bin/sh
# One backup run (spec 21.3): PostgreSQL dump + workspace and chat files + video media,
# checksums, integrity check, rotation, status file. Runs inside the `backup` service.
#   backup.sh            the scheduled backup (loop.sh, backup-now.sh):
#     /backups/daily/moloko-YYYYmmdd-HHMMSS.dump(.sha256)        pg_dump custom format
#     /backups/daily/workspaces-YYYYmmdd-HHMMSS.tar.gz(.sha256)  workspaces/ + files/ (chat files)
#     /backups/daily/media-YYYYmmdd-HHMMSS.tar(.sha256)          media/ without stock clips
#     /backups/weekly/…                                          links made on Sundays
#     /backups/status.json                                       last run, read by the app
#   backup.sh predeploy  before an update (deploy.sh): the dump and the workspace archive in
#     /backups/predeploy/, its own rotation (BACKUP_KEEP_PREDEPLOY); daily/, weekly/ and
#     status.json stay as they are, so a day of deploys never pushes the dailies out.
set -eu

umask 077  # dumps hold everything (chats, encrypted keys, password hashes): owner-only
ROOT=/backups
MODE="${1:-scheduled}"
KEEP_DAILY="${BACKUP_KEEP_DAILY:-7}"
KEEP_WEEKLY="${BACKUP_KEEP_WEEKLY:-4}"
KEEP_PREDEPLOY="${BACKUP_KEEP_PREDEPLOY:-5}"
TS="$(date -u +%Y%m%d-%H%M%S)"
case "$MODE" in
  scheduled) DIR="$ROOT/daily" ;;
  predeploy) DIR="$ROOT/predeploy" ;;
  *) echo "usage: backup.sh [predeploy]" >&2; exit 2 ;;
esac
mkdir -p "$ROOT/daily" "$ROOT/weekly" "$DIR"
chmod 755 "$ROOT" "$ROOT/daily" "$ROOT/weekly" "$DIR"  # the app may list them (status card), not read dumps

fail() {
  if [ "$MODE" = scheduled ]; then  # status.json describes the scheduled backups only
    printf '{"ok": false, "at": "%s", "error": "%s"}\n' "$(date -u +%FT%TZ)" "$1" > "$ROOT/status.json.tmp"
    mv "$ROOT/status.json.tmp" "$ROOT/status.json"
    chmod 644 "$ROOT/status.json"
  fi
  echo "backup failed: $1" >&2
  exit 1
}
checksum() { (cd "$DIR" && sha256sum "$(basename "$1")" > "$(basename "$1").sha256"); }

DUMP="$DIR/moloko-$TS.dump"
pg_dump -Fc --no-owner -f "$DUMP.tmp" || fail "pg_dump failed"
pg_restore --list "$DUMP.tmp" > /dev/null || fail "the dump cannot be read back"
mv "$DUMP.tmp" "$DUMP"
checksum "$DUMP"

# Workspaces and chat attachments (the `files` volume) in one archive.
FILES="$DIR/workspaces-$TS.tar.gz"
DIRS=""
for dir in workspaces files; do [ -d "/data/$dir" ] && DIRS="$DIRS $dir"; done
if [ -n "$DIRS" ]; then
  # Codex / Claude Code task transcripts stay out, as when they lived in the CLIs' homes.
  # shellcheck disable=SC2086  # DIRS is a list of plain directory names
  tar -czf "$FILES.tmp" -C /data --exclude 'workspaces/.cli-sessions' $DIRS \
    || fail "workspace archive failed"
  gzip -t "$FILES.tmp" || fail "the workspace archive is corrupt"
  mv "$FILES.tmp" "$FILES"
  checksum "$FILES"
fi

# Video studio media (recordings, voice-overs, finished videos). Stock clips are downloaded
# again when needed, so they stay out. Not gzipped: video does not compress, and a plain tar
# lets restic deduplicate unchanged files off-site. Media files never change once written,
# so while the list of files is the same, the new archive is a hard link to the previous
# one: seven dailies of an unchanged library take the space of one.
MEDIA="$DIR/media-$TS.tar"
if [ "$MODE" = scheduled ] && [ -d /data/media ]; then
  listing="$(cd /data && find media -path 'media/projects/*/stock' -prune -o -type f -exec stat -c '%n %s %Y' {} + | sort | sha256sum | cut -c1-64)"
  read -r last_listing last_media 2> /dev/null < "$ROOT/media-last" || true
  if [ "${last_listing:-}" = "$listing" ] && [ -f "$DIR/${last_media:-none}" ] && ln "$DIR/$last_media" "$MEDIA" 2> /dev/null; then
    sed "s/$last_media\$/$(basename "$MEDIA")/" "$DIR/$last_media.sha256" > "$MEDIA.sha256"
  else
    tar -cf "$MEDIA.tmp" -C /data --exclude 'media/projects/*/stock' media || fail "media archive failed"
    tar -tf "$MEDIA.tmp" > /dev/null || fail "the media archive is corrupt"
    mv "$MEDIA.tmp" "$MEDIA"
    checksum "$MEDIA"
  fi
  printf '%s %s\n' "$listing" "$(basename "$MEDIA")" > "$ROOT/media-last"
fi

if [ "$MODE" = scheduled ] && [ "$(date -u +%u)" = "7" ]; then  # Sunday: keep a weekly copy
  for f in "$DUMP" "$FILES" "$MEDIA"; do
    [ -f "$f" ] || continue
    for g in "$f" "$f.sha256"; do ln -f "$g" "$ROOT/weekly/" 2> /dev/null || cp "$g" "$ROOT/weekly/"; done
  done
fi

prune() {  # keep the newest $2 sets in $1
  ls -1t "$1"/moloko-*.dump 2>/dev/null | tail -n +"$(( $2 + 1 ))" | while read -r old; do
    stamp="$(basename "$old" .dump | sed 's/^moloko-//')"
    for f in "moloko-$stamp.dump" "workspaces-$stamp.tar.gz" "media-$stamp.tar"; do
      rm -f "${1:?}/$f" "$1/$f.sha256"
    done
  done
}
if [ "$MODE" = predeploy ]; then
  prune "$DIR" "$KEEP_PREDEPLOY"
  echo "backup ok: $DUMP ($(stat -c %s "$DUMP") bytes)"
  exit 0
fi
prune "$ROOT/daily" "$KEEP_DAILY"
prune "$ROOT/weekly" "$KEEP_WEEKLY"

size() { if [ -f "$1" ]; then stat -c %s "$1"; else echo 0; fi; }
name() { if [ -f "$1" ]; then basename "$1"; fi; }
printf '{"ok": true, "at": "%s", "database": "%s", "database_bytes": %s, "files": "%s", "files_bytes": %s, "media": "%s", "media_bytes": %s}\n' \
  "$(date -u +%FT%TZ)" "$(basename "$DUMP")" "$(size "$DUMP")" "$(name "$FILES")" "$(size "$FILES")" \
  "$(name "$MEDIA")" "$(size "$MEDIA")" > "$ROOT/status.json.tmp"
mv "$ROOT/status.json.tmp" "$ROOT/status.json"
chmod 644 "$ROOT/status.json"
echo "backup ok: $DUMP ($(size "$DUMP") bytes)"
