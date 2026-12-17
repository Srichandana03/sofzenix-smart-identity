#!/bin/sh
# Container entrypoint. Usage:
#   docker-entrypoint.sh migrate   one-shot: alembic upgrade head + idempotent base seed (roles, templates, products,
#                                  admin). Demo data only when SEED_DEMO=1 AND APP_ENV is not production.
#   docker-entrypoint.sh serve     (default) uvicorn behind the reverse proxy, WEB_CONCURRENCY workers.
#   docker-entrypoint.sh <cmd...>  anything else is executed as-is (e.g. python -m app.devtools totp).
set -eu
cmd="${1:-serve}"
case "$cmd" in
  migrate)
    alembic upgrade head
    if [ "${SEED_DEMO:-0}" = "1" ] && [ "${APP_ENV:-development}" != "production" ] && [ "${APP_ENV:-development}" != "demo" ]; then
      python -m app.seed --demo
    else
      python -m app.seed
    fi
    ;;
  serve)
    # Production: migrations run in the separate one-shot "migrate" service so replicas never race on them.
    # Elsewhere (docker-compose.yml for local review) they run here by default. RUN_MIGRATIONS=0/1 overrides.
    default_run=1
    if [ "${APP_ENV:-development}" = "production" ]; then default_run=0; fi
    if [ "${RUN_MIGRATIONS:-$default_run}" = "1" ]; then "$0" migrate; fi
    # Keep idle connections from the proxy in front (Next.js, Render, Caddy) open longer than the proxy does, so it
    # never reuses one the server has just closed (uvicorn's 5 s default reset 1 in ~7,500 proxied requests under load).
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
      --workers "${WEB_CONCURRENCY:-2}" --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}" \
      --timeout-keep-alive "${KEEP_ALIVE_SECONDS:-75}" --no-server-header
    ;;
  *)
    exec "$@"
    ;;
esac
