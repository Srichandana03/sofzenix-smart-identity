# Sofzenix Smart Digital Identity Platform

Digital visiting cards with permanent QR codes, managed by **one Sofzenix administrator**. The administrator adds a
client with the Add Client form (or approves a customer's submission from the website), optionally adds a photo and a
company brochure, and publishes. Every client gets a unique Sofzenix link and a permanent QR
code. **Visitors** scan the QR or open the link on any phone and see the client's published details without signing in.

## Features

- **Administrator console** (`/admin`, email + password sign-in): Dashboard (clients, published profiles, active QR
  codes and QR scans from the database), Add Client (manual form), Customer Submissions, Manage Clients, QR Codes,
  Settings, Logout.
- **Profile photos** are positioned by the administrator in a crop editor (drag, zoom, fit whole photo). No automatic
  or face-detection cropping is done, and backgrounds are never changed.
- **Clients**: search, view, edit, publish / unpublish, deactivate and delete. The original card images are stored
  unchanged.
- **Optional personal photo**: PNG, JPG or JPEG up to 5 MB. It is scaled to at most 800 px with metadata (GPS)
  removed, and shown in a round gold frame on the public profile. It can be added, previewed, replaced or removed.
- **Optional company brochure**: PDF (multi-page), PNG, JPG or JPEG, up to 2 MB by default (`BROCHURE_MAX_MB`). It is
  stored exactly as uploaded, and the public profile shows **View Brochure** and **Download Brochure** buttons.
- **Public client page** (`/p/<name>`, mobile-first): photo, name, designation, company, Call, WhatsApp, Email,
  Website, Directions, LinkedIn and other links, about text, **Save Contact** (vCard), Share, and the company
  brochure. Each item appears only when it exists, and visitors see only published details.
- **Permanent QR codes**: each client's QR encodes `PUBLIC_WEB_URL/q/<token>`. The token never changes, so edited
  details appear without reprinting. The gold-on-black QR can be downloaded as a PNG.
- **Physical visiting card**: black card with the gold name, designation and company on the front, and the client's
  QR with "powered by / Sofzenix" on the back. CR80 size (85.60 × 53.98 mm) at 300 DPI. Options: preview, download
  the front or back PNG or both (ZIP), and print at actual card size from the browser. Photos and brochures never
  appear on the card.
- **Homepage**: the official Sofzenix IT Solutions logo and company QR code.

## Technology

| Layer | Technology |
|---|---|
| Website | Next.js 16 (App Router), TypeScript, Tailwind CSS 4 |
| API | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, Alembic migrations |
| Database | MySQL 8.4 LTS (tested on 8.4.13) through PyMySQL; SQLite for quick local development and tests |
| QR | Segno (QR generation), zxing-cpp (independent QR check) |
| Images and cards | Pillow, ReportLab, pypdfium2, pypdf (brochure checks); embedded open-licence fonts (licences included) |
| Production | Render (two Docker services + external MySQL 8.4, `render.yaml`) or one VPS with Docker Compose (Caddy HTTPS, MySQL 8.4, ClamAV, nightly backups) |

## Project structure

```
backend/            FastAPI application
  app/              core (config, security), models, API routes, services (storage, QR, cards, ...)
  alembic/          database migrations
  tests/            automated tests (pytest)
  scripts/          sample cards, branding, documentation generators
frontend/           Next.js website (admin console, public profiles); e2e/ = browser tests (Playwright)
deploy/             production Caddyfile, backup and restore scripts, environment example, local test stack
docs/               guides (see below)
references/         official Sofzenix branding originals and fictional sample cards
docker-compose.yml       local all-in-one stack
docker-compose.prod.yml  production stack
```

## Documentation

| Document | Contents |
|---|---|
| [`docs/ADMIN_USER_GUIDE.md`](docs/ADMIN_USER_GUIDE.md) | Day-to-day use: sign-in, Add Client, customer submissions, photos, brochures, publishing, QR codes, printing cards |
| [`docs/PRODUCTION_DEPLOYMENT.md`](docs/PRODUCTION_DEPLOYMENT.md) | Server requirements, installation with Docker, domain, HTTPS, backups, updates, rollback |
| [`docs/QR_CODE_GUIDE.md`](docs/QR_CODE_GUIDE.md) | How permanent QR codes work, setting the final domain, verifying before printing |
| [`docs/ADMIN_SETUP.md`](docs/ADMIN_SETUP.md) | Creating the administrator securely, password rules, recovery |
| [`docs/HANDOVER.md`](docs/HANDOVER.md) | Package contents, local installation, configuration reference, maintenance |
| [`docs/TEST_AND_HANDOVER_REPORT.md`](docs/TEST_AND_HANDOVER_REPORT.md) | Test results, limits, memory measurements, known limitations, deployment checklist |
| [`docs/TESTING.md`](docs/TESTING.md) | Running the automated tests |
| [`PHYSICAL_PVC_TESTING_CHECKLIST.md`](PHYSICAL_PVC_TESTING_CHECKLIST.md) | Test-printing and scanning cards before a batch |
| [`docs/API.md`](docs/API.md), [`docs/ERD.md`](docs/ERD.md), [`docs/schema_mysql.sql`](docs/schema_mysql.sql) | REST API, data model, MySQL schema (as created by the migrations) |

## Prerequisites

- Production: a Linux VPS with Docker Engine and the Compose plugin (`docs/PRODUCTION_DEPLOYMENT.md`).
- Local development: Python 3.12+, Node.js 20+ (22 recommended); optionally Docker.

## Local installation and running

Backend:

```bash
cd backend
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt -c constraints.txt     # Windows: .venv\Scripts\python
cp .env.example .env                                        # local settings (SQLite by default)
.venv/bin/python -m alembic upgrade head                    # create the database schema
.venv/bin/python -m app.seed                                # built-in reference data
.venv/bin/python -m app.admin_cli create-admin --email <email> --name "<name>"   # asks for the password
.venv/bin/python -m uvicorn app.main:app --port 8000
```

Frontend:

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run build && npm start      # http://localhost:3000 (npm run dev for development); /api/v1 goes to :8000
```

Sign in at http://localhost:3000/login. All-in-one with Docker: `docker compose up --build`.

To scan QR codes with a phone during local testing, `PUBLIC_WEB_URL` must be an address the phone can reach
(`python -m app.devtools lan` prints the commands). Such addresses are for testing only, and production requires
the permanent `https://` domain (`docs/QR_CODE_GUIDE.md`).

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q && .venv/bin/python -m ruff check .
cd frontend && npm run lint && npm run typecheck && npm run build && npm run e2e
```

See [`docs/TESTING.md`](docs/TESTING.md).

## Production deployment (overview)

**Render + external MySQL 8.4:** follow [`docs/RENDER_DEPLOYMENT.md`](docs/RENDER_DEPLOYMENT.md) (`render.yaml`
creates the two services; the database is an external MySQL 8.4 server; each service measured well below 512 MB).

**One VPS with Docker Compose:**

1. Rent a Linux VPS (4 GB RAM minimum, 8 GB recommended) and install Docker.
2. Point the final domain's DNS record at the server.
3. Copy `deploy/production.env.example` to `.env` and `backend/.env.production.example` to
   `backend/.env.production`, then fill them in.
4. Run `docker compose -f docker-compose.prod.yml up -d --build`. On the first start MySQL 8.4 is set up and every
   table and the built-in data are created automatically (no SQL file to import); HTTPS is set up automatically.
5. Create the administrator with `python -m app.admin_cli create-admin` and sign in.

Full instructions, including a Hostinger VPS section: [`docs/PRODUCTION_DEPLOYMENT.md`](docs/PRODUCTION_DEPLOYMENT.md).
The separate `Sofzenix-Premium-MySQL-Database.zip` (an empty database made by the same migrations) is needed only to set up
the database by hand on a MySQL 8.4 server outside Docker; its `README.txt` explains how.

## Retained, switched-off code

The source code still contains modules from an earlier, larger scope (`COMMERCE_ENABLED=false`,
`PUBLIC_SIGNUP_ENABLED=false`). They are switched off: their pages and API routes answer "not found", and they are
not part of this delivery.
