#!/bin/sh
# Creates deploy/integration/.env with random local-only credentials (gitignored, never commit it).
# Re-running keeps an existing file; delete it AND the stack's volumes (`it.sh destroy`) to rotate.
set -eu
cd "$(dirname "$0")"
if [ -f .env ]; then echo "deploy/integration/.env exists; keeping it"; exit 0; fi
rnd() { python -c "import secrets; print(secrets.token_urlsafe($1))" 2>/dev/null || head -c "$1" /dev/urandom | base64 | tr -d '/+=\n'; }
umask 077
cat > .env <<ENV
# Local integration stack only (deploy/integration/compose.yml). Generated $(date -u +%Y-%m-%dT%H:%M:%SZ). Not for production.
IT_MYSQL_PASSWORD=$(rnd 24)
IT_MYSQL_ROOT_PASSWORD=$(rnd 24)
IT_SECRET_KEY=$(rnd 48)
IT_ADMIN_PASSWORD=It!$(rnd 18)
IT_S3_ACCESS_KEY=it$(rnd 12)
IT_S3_SECRET_KEY=$(rnd 32)
# Host ports (bound to 127.0.0.1 only). The demo dev servers keep 3000/8000.
IT_HTTP_PORT=8088
IT_MAILPIT_PORT=8025
ENV
echo "wrote deploy/integration/.env"
