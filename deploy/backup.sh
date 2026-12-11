#!/bin/sh
# One PostgreSQL backup: pg_dump custom format, verified with pg_restore --list, pruned by age.
# Env: PGHOST PGUSER PGPASSWORD PGDATABASE (libpq), BACKUP_DIR (default /backups), BACKUP_RETENTION_DAYS (default 14),
#      BACKUP_UPLOAD_CMD (optional; "{file}" is replaced by the dump path, e.g. "aws s3 cp {file} s3://bucket/db/").
set -eu
dir="${BACKUP_DIR:-/backups}"
keep="${BACKUP_RETENTION_DAYS:-14}"
mkdir -p "$dir"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
file="$dir/${PGDATABASE:-sofzenix}-$stamp.dump"
tmp="$file.partial"

pg_dump --format=custom --compress=9 --no-owner --no-privileges --file="$tmp"
# A dump that pg_restore cannot list is not a backup.
pg_restore --list "$tmp" > /dev/null
mv "$tmp" "$file"
sha256sum "$file" > "$file.sha256"
echo "backup ok: $file ($(du -h "$file" | cut -f1))"

if [ -n "${BACKUP_UPLOAD_CMD:-}" ]; then
  sh -c "$(echo "$BACKUP_UPLOAD_CMD" | sed "s|{file}|$file|g")"
  echo "uploaded: $file"
fi

find "$dir" -name '*.dump' -type f -mtime +"$keep" -print -delete
find "$dir" -name '*.dump.sha256' -type f -mtime +"$keep" -delete
find "$dir" -name '*.partial' -type f -mmin +120 -delete
