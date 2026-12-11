#!/bin/sh
# Restore a pg_dump custom-format backup.
#   deploy/restore.sh <dump-file> [target-database]
# Default target is a NEW scratch database "<PGDATABASE>_restore" (restore drill: nothing live is touched).
# To restore over production: stop backend/frontend first, then pass the live database name and set CONFIRM=yes.
# Env: PGHOST PGUSER PGPASSWORD PGDATABASE (libpq).
set -eu
file="${1:?usage: restore.sh <dump-file> [target-db]}"
target="${2:-${PGDATABASE:-sofzenix}_restore}"
[ -f "$file" ] || { echo "no such file: $file" >&2; exit 1; }
if [ -f "$file.sha256" ]; then (cd "$(dirname "$file")" && sha256sum -c "$(basename "$file").sha256"); fi
pg_restore --list "$file" > /dev/null

if [ "$target" = "${PGDATABASE:-sofzenix}" ] && [ "${CONFIRM:-}" != "yes" ]; then
  echo "Refusing to overwrite the live database '$target' without CONFIRM=yes (stop the app first)." >&2
  exit 2
fi

psql -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS \"$target\" WITH (FORCE)" \
                                    -c "CREATE DATABASE \"$target\""
pg_restore --dbname="$target" --no-owner --no-privileges --exit-on-error "$file"

# Sanity checks: schema version and core row counts.
psql -d "$target" -v ON_ERROR_STOP=1 -At -c "SELECT 'alembic_version=' || version_num FROM alembic_version" \
  -c "SELECT 'users=' || count(*) FROM users" -c "SELECT 'profiles=' || count(*) FROM profiles" \
  -c "SELECT 'orders=' || count(*) FROM orders" -c "SELECT 'payments=' || count(*) FROM payments"
echo "restore ok into database '$target'"
