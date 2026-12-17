# Handover guide — Sofzenix Smart Digital Identity Platform

**One administrator** adds clients with the Add Client form (or approves a customer's submission from the website),
optionally adds a personal photo (positioned in the photo editor) and a company brochure, and publishes. Every client gets
a unique Sofzenix link and a permanent QR code. Visitors scan the QR and see the client's published details without
signing in. The administrator signs in with email and password only.

The delivered installation starts **empty**: no clients, QR codes or scan history, and no administrator until one is
created (`ADMIN_SETUP.md`).

## 1. What is in the package

| Folder / file | Contents |
|---|---|
| `backend/` | FastAPI API (Python 3.12), models, Alembic migrations (`backend/alembic/versions`), file checks, QR and card generation, tests, Dockerfile |
| `frontend/` | Next.js website (admin console, public profiles), browser tests (`frontend/e2e`), Dockerfile, `package-lock.json` |
| `docker-compose.yml` | Local all-in-one stack (MySQL 8.4 + API + website) |
| `docker-compose.prod.yml`, `deploy/` | Production stack (Caddy HTTPS, ClamAV, backups), backup/restore scripts, environment example, local integration test stack (`deploy/integration`) |
| `backend/.env.example`, `backend/.env.production.example`, `deploy/production.env.example`, `frontend/.env.example` | Environment variable examples with placeholders only |
| `references/company-branding/` | Original Sofzenix logo and company QR code. The gold homepage versions are in `frontend/public/branding/` (`python -m scripts.company_branding` recreates them and checks that the QR still opens `https://www.sofzenix.com/`) |
| `references/sample-cards/` | Fictional sample cards for the tests of the retired card upload/OCR code (`python -m scripts.sample_cards`) |
| `backend/app/assets/fonts/` | Embedded card fonts and their licences (SIL OFL, Bitstream Vera) |
| `docs/` | Guides (below), API reference, data model and MySQL schema |

Not included: secrets, passwords, databases, uploaded files, real client cards, photos or brochures,
`node_modules`, Python virtual environments, build output and test artefacts.

| Guide | For |
|---|---|
| [`ADMIN_USER_GUIDE.md`](ADMIN_USER_GUIDE.md) | Daily use of the admin console |
| [`ADMIN_SETUP.md`](ADMIN_SETUP.md) | Creating the administrator, passwords, recovery |
| [`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md) | Server requirements, installation, HTTPS, backups, updates, rollback |
| [`QR_CODE_GUIDE.md`](QR_CODE_GUIDE.md) | Permanent QR tokens, the final domain, verification before printing |
| [`TEST_AND_HANDOVER_REPORT.md`](TEST_AND_HANDOVER_REPORT.md) | Test results, limits, memory, known limitations, checklist |
| [`TESTING.md`](TESTING.md) | Running the automated tests |

## 2. Install and run locally

Requirements: Python 3.12+ and Node.js 20+ (22 recommended), or Docker Desktop.

**With Docker (simplest):**

```bash
docker compose up --build          # website http://localhost:3000, API http://localhost:8000
docker compose exec backend python -m app.admin_cli create-admin --email <email> --name "<name>"
```

Production on Render with an external MySQL 8.4 database: [`RENDER_DEPLOYMENT.md`](RENDER_DEPLOYMENT.md).

**Without Docker:**

```bash
cd backend
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -c constraints.txt     # Windows: .venv\Scripts\python
cp .env.example .env                                          # SQLite by default; or set DATABASE_URL to MySQL 8.4
.venv/bin/python -m alembic upgrade head                      # create / upgrade the schema
.venv/bin/python -m app.seed                                  # built-in reference data
.venv/bin/python -m app.admin_cli create-admin --email <email> --name "<name>"   # asks for the password
.venv/bin/python -m uvicorn app.main:app --port 8000

cd ../frontend
cp .env.example .env.local
npm ci
npm run build && npm start                                    # http://localhost:3000
```

`DATABASE_URL` for MySQL: `mysql+pymysql://<user>:<password>@<host>:3306/<database>?charset=utf8mb4` (`mysql://…` is
accepted and completed automatically). Use a database user with rights on that one database, never `root`. Create
the database with `CREATE DATABASE sofzenix CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;` (every table sets its
own character set and collation, so the database default is not critical).

**Retired card upload and OCR.** Uploading visiting cards with automatic reading was retired at the client's request:
`CARD_UPLOAD_ENABLED=false`, and the OCR engine is not installed in production. The code stays in the repository;
to bring it back: `pip install -r requirements-ocr.txt`, `python -m app.services.ocr --warm`, `CARD_UPLOAD_ENABLED=true`
(about 300 MB more memory).

## 3. Configuration reference (backend)

| Variable | Delivered value |
|---|---|
| `APP_ENV` | `production` on the server (`development` locally) |
| `DATABASE_URL` | MySQL 8.4, application user (set by `docker-compose.prod.yml` from `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`) |
| `SECRET_KEY` | random, 32+ characters |
| `PUBLIC_WEB_URL`, `CORS_ORIGINS`, `COOKIE_SECURE=true` | the permanent `https://` domain (set from `DOMAIN` by the compose file) |
| `STORAGE_BACKEND` | `database`: card images, photos and brochures are stored in MySQL and included in its backups |
| `MAX_UPLOAD_MB` | `5`: profile photos |
| `BROCHURE_MAX_MB` | `2`: company brochures (1–20; also raise Caddy's `request_body max_size` above 5) |
| `MALWARE_SCANNER` | `clamav` on a VPS (set by the compose file); `none` on Render (allowed only while commerce and public sign-up are off: only the administrator uploads) |
| `EMAIL_BACKEND=smtp`, `SMTP_*`, `EMAIL_FROM` | required in production (password-reset emails) |
| `COMMERCE_ENABLED`, `PUBLIC_SIGNUP_ENABLED` | `false` |
| `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` | leave empty; create the administrator with `admin_cli` (`ADMIN_SETUP.md`) |
| `WEB_CONCURRENCY` (`.env`) | `2` API worker processes |

The backend refuses to start when a required production setting is missing or unsafe, and prints the reason.

## 4. Fixed limits

| Item | Limit |
|---|---|
| Visiting card image | PNG, 5 MB, 17 megapixels (larger scans are refused with a message; older larger scans open for manual entry) |
| Personal photo | PNG (up to 16 MP) or JPG/JPEG (up to 25 MP), 5 MB; stored at most 800 px, without metadata |
| Company brochure | PDF (up to 300 pages), PNG or JPG/JPEG (up to 40 MP), 2 MB by default; stored unchanged |
| Card output | CR80 85.60 × 53.98 mm, 300 DPI, 1012 × 638 px PNG per side |

## 5. Maintenance

- **Updates, rollback and backups**: [`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md), sections 10–13.
- **Health**: `docker compose -f docker-compose.prod.yml ps` (all services healthy) and
  `https://<domain>/api/v1/health`.
- **Administrator**: change the password from **Settings**; use **Sign out of all devices** if a device is lost.
- **Storage**: uploaded files live in the database. Files of deleted clients are removed with the client. Uploads that
  were never saved to a client are removed after 24 hours. Files referenced by any client or published version are
  always kept.
- **Domain**: choose it once; cards printed with one domain keep that address ([`QR_CODE_GUIDE.md`](QR_CODE_GUIDE.md)).

## 6. Retained, switched-off code

The source code still contains modules from an earlier, larger scope (`COMMERCE_ENABLED=false`,
`PUBLIC_SIGNUP_ENABLED=false`, plus the `scheduler` service under the compose profile `commerce`). Their pages and API
routes answer "not found", and they are not part of this delivery. Leave them switched off.
