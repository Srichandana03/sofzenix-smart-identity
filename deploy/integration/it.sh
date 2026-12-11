#!/bin/sh
# Local integration stack (Docker). Run from anywhere: sh deploy/integration/it.sh <command>
#   up        generate local secrets if missing, build images, start everything, wait until healthy
#   status    containers and health
#   test      PostgreSQL migration round trip + full backend suite on PostgreSQL + live-service integration tests
#   e2e       Playwright against http://localhost:${IT_HTTP_PORT} (needs `npm install` in frontend/)
#   backup    run one backup now and restore it into a scratch database (restore drill)
#   logs [s]  follow logs
#   down      stop and remove containers (volumes, data and images are kept)
#   destroy   down + delete this stack's volumes (database, uploads, ClamAV signatures, backups)
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here"
dc() { docker compose "$@"; }

case "${1:-}" in
  up)
    sh ./make-env.sh
    dc --profile tools build
    dc up -d --wait --wait-timeout 900
    dc ps
    . ./.env
    echo "Web: http://localhost:${IT_HTTP_PORT:-8088}   Mail inbox: http://localhost:${IT_MAILPIT_PORT:-8025}"
    ;;
  status) dc ps -a ;;
  test)
    dc run --rm -T tests sh -c '
      set -e
      echo "== PostgreSQL migrations: upgrade, downgrade base, re-upgrade, drift check (scratch database)"
      DATABASE_URL=$MIGRATIONS_DATABASE_URL alembic upgrade head
      DATABASE_URL=$MIGRATIONS_DATABASE_URL alembic downgrade base
      DATABASE_URL=$MIGRATIONS_DATABASE_URL alembic upgrade head
      DATABASE_URL=$MIGRATIONS_DATABASE_URL alembic check
      echo "== Backend suite on PostgreSQL (REQUIRE_TEST_DIALECT=postgresql: fails if it is not)"
      python -m pytest -q --ignore=tests/integration
      echo "== Live local services: ClamAV, Mailpit SMTP, SeaweedFS S3"
      python -m pytest -q tests/integration'
    ;;
  e2e)
    . ./.env
    cd ../../frontend
    E2E_BASE_URL="http://localhost:${IT_HTTP_PORT:-8088}" E2E_MAILPIT_URL="http://localhost:${IT_MAILPIT_PORT:-8025}" \
      E2E_ADMIN_PASSWORD="$IT_ADMIN_PASSWORD" E2E_DB_PATH=/nonexistent/none.db npx playwright test
    ;;
  backup)
    dc exec -T backup sh /usr/local/bin/backup.sh
    latest="$(dc exec -T backup sh -c 'ls -1t /backups/*.dump | head -1')"
    dc exec -T backup sh /usr/local/bin/restore.sh "$latest"
    ;;
  logs) shift; dc logs -f "$@" ;;
  down) dc --profile tools down ;;
  destroy) dc --profile tools down -v ;;
  *) sed -n '2,12p' "$0"; exit 2 ;;
esac
