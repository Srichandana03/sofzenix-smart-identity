# Sofzenix Smart Digital Identity Platform

Digital visiting cards with permanent QR codes, managed by **one Sofzenix administrator**. The administrator uploads a
client's existing visiting card (PNG, front and optional back); **free, open-source OCR** running on the server reads
the details; the administrator reviews and corrects them and saves the client. Every client gets a unique Sofzenix
link and a permanent QR code. **Visitors** scan the QR or open the link on any phone and see the client's published
details without logging in.

## What it does

- **Administrator console** (`/admin`, email + password sign-in): Dashboard (clients, published, active QR codes, QR
  scans in the last 30 days), Upload Visiting Card, Manage Clients, QR Codes, Settings, Logout.
- **OCR**: RapidOCR with PaddleOCR PP-OCRv5 models on ONNX Runtime, offline, no paid API. It only suggests values from
  text found on the card; the administrator reviews everything before saving. A QR already printed on the card is
  shown for reference only.
- **Clients**: search, view, edit, publish / unpublish and delete. The original card images are stored unchanged.
- **Permanent QR codes**: each client's QR encodes `PUBLIC_WEB_URL/q/<token>`. The token never changes, so updated
  details appear without reprinting. Download the gold-on-black QR as PNG.
- **Public client page** (`/p/<name>`, mobile-first): Call, WhatsApp, Email, Website, Directions, Save Contact,
  Share, each shown only when the detail exists. Only published details are visible.
- **Physical visiting card**: black card with the gold name, designation and company on the front, the client's QR
  on the back and "powered by / Sofzenix" in the bottom-left corner. CR80 (85.60 × 53.98 mm) at 300 DPI: preview,
  download front / back PNG or both (ZIP), and print at the actual card size from the browser.
- **Homepage**: the official Sofzenix IT Solutions logo and the company QR code (opens `https://www.sofzenix.com/`).

## Documentation

| Document | Contents |
|---|---|
| [`docs/HANDOVER.md`](docs/HANDOVER.md) | Overview, local installation, daily use, domain, backup and restore, maintenance |
| [`docs/ADMIN_SETUP.md`](docs/ADMIN_SETUP.md) | Creating the single administrator securely, sign-in, password rules, recovery |
| [`docs/HOSTINGER_DEPLOYMENT.md`](docs/HOSTINGER_DEPLOYMENT.md) | Hostinger VPS, Docker, DNS, HTTPS, `PUBLIC_WEB_URL`, verifying QR codes |
| [`PHYSICAL_PVC_TESTING_CHECKLIST.md`](PHYSICAL_PVC_TESTING_CHECKLIST.md) | Test-printing and scanning cards before a batch |
| [`docs/TESTING.md`](docs/TESTING.md) | Automated tests |
| [`docs/API.md`](docs/API.md), [`docs/ERD.md`](docs/ERD.md), [`docs/schema_postgres.sql`](docs/schema_postgres.sql) | REST API, data model, PostgreSQL schema |

The website is **not deployed**. Hosting and the official domain are set up by Sofzenix
(`docs/HOSTINGER_DEPLOYMENT.md`).

## Stack

| Layer | Technology |
|---|---|
| Web | Next.js 16 (App Router), TypeScript, Tailwind CSS 4 |
| API | FastAPI, SQLAlchemy 2, Pydantic 2, Alembic |
| Database | PostgreSQL 16 (SQLite for local development and tests) |
| OCR and QR | RapidOCR 3 on ONNX Runtime, Segno (QR generation), zxing-cpp (QR verification) |
| Card images | ReportLab, pypdfium2, Pillow; embedded open-licence fonts (`backend/app/assets/fonts`, licences included) |
| Production | Docker Compose, Caddy (automatic HTTPS), ClamAV (upload scanning), nightly PostgreSQL backups |

## Local development

Backend (Python 3.12+):

```bash
cd backend
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt     # Windows: .venv\Scripts\python
cp .env.example .env
.venv/bin/python -m alembic upgrade head                    # create the database schema
.venv/bin/python -m app.seed                                # roles and built-in card templates
.venv/bin/python -m app.admin_cli create-admin --email <email> --name "<name>"   # asks for the password
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

Frontend (Node.js 20+):

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev          # http://localhost:3000, forwards /api/v1 to http://localhost:8000
```

Sign in at http://localhost:3000/login. Full stack with Docker: `docker compose up --build`.

To scan QR codes with a phone during development, `PUBLIC_WEB_URL` must be an address the phone can reach
(`python -m app.devtools lan` prints the commands). Such addresses are for testing only; production requires the
permanent `https://` domain.

## Tests and checks

```bash
cd backend && .venv/bin/python -m pytest -q && .venv/bin/python -m ruff check .
cd frontend && npm run lint && npx tsc --noEmit && npm run build && npm run e2e
python deploy/make_handover_zip.py        # handover ZIP in dist/ (refuses secrets, databases, logs)
```

See [`docs/TESTING.md`](docs/TESTING.md).

## Switched-off features

Earlier commercial features (orders, payments, printing operators, company portal, public sign-up, employee
resumes) remain in the source code but are disabled (`COMMERCE_ENABLED=false`, `PUBLIC_SIGNUP_ENABLED=false`); their
pages and API routes answer "not found". They are not part of this delivery.
