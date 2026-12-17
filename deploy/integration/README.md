# Local integration stack (Docker)

The production topology with local stand-ins for the external providers, for testing on a developer machine.
It is **not** a production deployment and does **not** verify Razorpay, a real SMTP provider, AWS S3/R2 or a
print vendor.

| Service | Image | Role | Reachable from the host |
|---|---|---|---|
| db | `mysql:8.4` | application DB `sofzenix` (user `sofzenix_app`, never root) plus disposable `sofzenix_test`, `sofzenix_migrations` and `sofzenix_restore` | no (internal-only network) |
| clamav | `clamav/clamav:stable` | clamd malware scanning; signatures kept current by freshclam in a volume | no |
| mailpit | `axllent/mailpit` | SMTP test inbox (captures mail, delivers nothing outside) | inbox UI `127.0.0.1:8025` |
| s3 | `chrislusf/seaweedfs` | S3-compatible object storage, private buckets `sofzenix-it` and `sofzenix-it-test` | through Caddy only (presigned URLs) |
| migrate / s3-init | backend image | one-shot: `alembic upgrade head` + seed (demo data, dev only); bucket creation | - |
| backend | `sofzenix-it/backend:local` | FastAPI, read-only root filesystem, 1 worker (the mock gateway keeps state in memory) | no |
| scheduler | backend image | `python -m app.jobs reconcile` loop; healthy while the last run succeeded recently | no |
| frontend | `sofzenix-it/frontend:local` | Next.js standalone, read-only root filesystem | no |
| caddy | `caddy:2-alpine` | `/api/*` to FastAPI, `/sofzenix-it/*` to S3 (presigned downloads), the rest to Next.js | `127.0.0.1:8088` |
| backup | `mysql:8.4` | `deploy/backup.sh` (mysqldump) at start and nightly; `restore.sh` for drills | no |
| tests (profile `tools`) | `sofzenix-it/backend-test:local` | pytest with the backend source mounted **read-only** | no |

MinIO no longer publishes container images on Docker Hub, so SeaweedFS (Apache-2.0) is the S3-compatible service.

Differences from production, all deliberate: `APP_ENV=development`, plain HTTP on localhost, `COOKIE_SECURE=false`,
SMTP without STARTTLS (Mailpit has no certificate), **mock payments** (flagged `payments_simulated: true`; no
Razorpay credentials are configured), and demo seed data. Starting the same image with `APP_ENV=production` and
this configuration is refused, and the only reasons given are mock payments and missing HTTPS.

## Commands

```sh
sh deploy/integration/it.sh up        # creates deploy/integration/.env (random local secrets, gitignored), builds, starts, waits
sh deploy/integration/it.sh status
sh deploy/integration/it.sh test      # migrations round trip + full suite on MySQL + ClamAV/SMTP/S3 tests
sh deploy/integration/it.sh e2e       # Playwright against http://localhost:8088 (MFA on, mail read from Mailpit)
sh deploy/integration/it.sh backup    # backup now + restore drill into sofzenix_restore
sh deploy/integration/it.sh down      # stop (keeps data)
sh deploy/integration/it.sh destroy   # stop and delete this stack's volumes
```

Plain compose works too: `docker compose -f deploy/integration/compose.yml up -d` (after `make-env.sh`).

- Web app: http://localhost:8088. Sign in as `admin@sofzenix.local` with `IT_ADMIN_PASSWORD` from
  `deploy/integration/.env`; staff TOTP: `docker compose -f deploy/integration/compose.yml exec backend python -m app.devtools totp`.
  Demo users use the demo password printed by the migrate job.
- Mail inbox: http://localhost:8025.
- The demo dev servers (SQLite, ports 3000/8000) are separate and unaffected.

The test runner mounts `backend/` read-only and talks only to `sofzenix_test` / `sofzenix_migrations`, which every
test run drops and recreates. Never point `TEST_DATABASE_URL` at a database holding data.
