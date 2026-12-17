#!/bin/sh
# Restore a backup made by deploy/backup.sh (gzip-compressed mysqldump).
#   deploy/restore.sh <backup.sql.gz> [target-database]
# Default target is a NEW scratch database "<DB_NAME>_restore" (restore drill: nothing live is touched; the
# application user may use it thanks to deploy/mysql-init). To restore over production: stop backend/frontend
# first, then pass the live database name and set CONFIRM=yes.
# Env: DB_HOST DB_USER DB_PASSWORD DB_NAME.
set -eu
file="${1:?usage: restore.sh <backup.sql.gz> [target-db]}"
live="${DB_NAME:-sofzenix}"
target="${2:-${live}_restore}"
[ -f "$file" ] || { echo "no such file: $file" >&2; exit 1; }
if [ -f "$file.sha256" ]; then (cd "$(dirname "$file")" && sha256sum -c "$(basename "$file").sha256"); fi
gzip -t "$file"
case "$target" in *[!A-Za-z0-9_]*) echo "invalid database name: $target" >&2; exit 1 ;; esac

if [ "$target" = "$live" ] && [ "${CONFIRM:-}" != "yes" ]; then
  echo "Refusing to overwrite the live database '$target' without CONFIRM=yes (stop the app first)." >&2
  exit 2
fi

umask 077
cnf="$(mktemp)"
trap 'rm -f "$cnf"' EXIT
printf '[client]\nhost=%s\nuser=%s\npassword="%s"\ndefault-character-set=utf8mb4\n' \
  "${DB_HOST:-db}" "${DB_USER:?DB_USER is not set}" "${DB_PASSWORD:?DB_PASSWORD is not set}" > "$cnf"

mysql --defaults-extra-file="$cnf" -e "DROP DATABASE IF EXISTS \`$target\`;
  CREATE DATABASE \`$target\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;"
gzip -dc "$file" | mysql --defaults-extra-file="$cnf" "$target"

# Sanity checks: schema version and core row counts.
mysql --defaults-extra-file="$cnf" -N "$target" -e "SELECT CONCAT('alembic_version=', version_num) FROM alembic_version;
  SELECT CONCAT('users=', COUNT(*)) FROM users; SELECT CONCAT('profiles=', COUNT(*)) FROM profiles;
  SELECT CONCAT('qr_codes=', COUNT(*)) FROM qr_codes; SELECT CONCAT('stored_files=', COUNT(*)) FROM stored_files;"
echo "restore ok into database '$target'"
