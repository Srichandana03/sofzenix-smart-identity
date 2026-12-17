#!/bin/sh
# One MySQL backup: mysqldump of the application database (one consistent InnoDB snapshot, binary file data written
# as hex), gzip-compressed, verified (archive test + mysqldump's completion marker), pruned by age.
# Env: DB_HOST DB_USER DB_PASSWORD DB_NAME, BACKUP_DIR (default /backups), BACKUP_RETENTION_DAYS (default 14),
#      BACKUP_UPLOAD_CMD (optional; "{file}" is replaced by the dump path, e.g. "aws s3 cp {file} s3://bucket/db/").
# The dump has no CREATE DATABASE/USE statement: it restores into any (new, empty) database (deploy/restore.sh).
set -eu
dir="${BACKUP_DIR:-/backups}"
keep="${BACKUP_RETENTION_DAYS:-14}"
db="${DB_NAME:-sofzenix}"
mkdir -p "$dir"
umask 077
# Credentials go to a private option file, never onto the command line (visible in the process list).
cnf="$(mktemp)"
trap 'rm -f "$cnf"' EXIT
printf '[client]\nhost=%s\nuser=%s\npassword="%s"\ndefault-character-set=utf8mb4\n' \
  "${DB_HOST:-db}" "${DB_USER:?DB_USER is not set}" "${DB_PASSWORD:?DB_PASSWORD is not set}" > "$cnf"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
file="$dir/$db-$stamp.sql.gz"
tmp="$file.partial"

mysqldump --defaults-extra-file="$cnf" --single-transaction --quick --hex-blob --no-tablespaces \
  --set-gtid-purged=OFF "$db" | gzip -9 > "$tmp"
# A dump that is not complete is not a backup (sh has no pipefail: check the archive and mysqldump's last line).
gzip -t "$tmp"
gzip -dc "$tmp" | tail -n 1 | grep -q "^-- Dump completed" || { echo "backup INCOMPLETE: $tmp" >&2; exit 1; }
mv "$tmp" "$file"
sha256sum "$file" > "$file.sha256"
echo "backup ok: $file ($(du -h "$file" | cut -f1))"

if [ -n "${BACKUP_UPLOAD_CMD:-}" ]; then
  sh -c "$(echo "$BACKUP_UPLOAD_CMD" | sed "s|{file}|$file|g")"
  echo "uploaded: $file"
fi

find "$dir" -name '*.sql.gz' -type f -mtime +"$keep" -print -delete
find "$dir" -name '*.sql.gz.sha256' -type f -mtime +"$keep" -delete
find "$dir" -name '*.partial' -type f -mmin +120 -delete
