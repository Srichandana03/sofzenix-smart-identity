#!/bin/sh
# Disposable databases next to the application database (first container start only), all usable by the
# application user and nothing else:
#   <db>_test        pytest (TEST_DATABASE_URL; tables are created once, then emptied before every test)
#   <db>_migrations  alembic upgrade/downgrade/re-upgrade round trip
#   <db>_restore     restore drill (deploy/restore.sh), as deploy/mysql-init grants in production
set -eu
sql=""
for suffix in test migrations; do
  sql="$sql CREATE DATABASE \`${MYSQL_DATABASE}_${suffix}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;"
done
for suffix in test migrations restore; do
  name="$(printf '%s' "${MYSQL_DATABASE}_${suffix}" | sed 's/_/\\_/g')"   # "_" is a wildcard in GRANT names
  sql="$sql GRANT ALL PRIVILEGES ON \`${name}\`.* TO '${MYSQL_USER}'@'%';"
done
printf '%s\n' "$sql" | mysql --protocol=socket -uroot --password="$MYSQL_ROOT_PASSWORD"
