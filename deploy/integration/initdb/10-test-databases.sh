#!/bin/sh
# Disposable databases next to the application database (first container start only):
#   <db>_test        pytest (TEST_DATABASE_URL; every test drops and recreates all tables)
#   <db>_migrations  alembic upgrade/downgrade/re-upgrade round trip
set -eu
for suffix in test migrations; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
       -c "CREATE DATABASE \"${POSTGRES_DB}_${suffix}\" OWNER \"$POSTGRES_USER\""
done
