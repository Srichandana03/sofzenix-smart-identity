# Handover guide — Sofzenix Smart Digital Identity Platform

**One administrator** (Sathish sir) uploads clients' visiting cards as PNG, the details are read automatically with
free, open-source OCR, he reviews and saves them, and every client gets a unique Sofzenix link and a permanent QR code.
Visitors scan the QR and see the client's published details without logging in. The administrator signs in with
email and password only (no verification code). Earlier commercial features (payments, orders, staff accounts,
resumes) remain in the source code, switched off.

The delivered installation starts **empty**: no clients, no QR codes, no scan history. The dashboard counts what is in
the database, so it shows 0 until the first client is saved and published.

## 1. What is in the package

| Folder / file | Contents |
|---|---|
| `backend/` | FastAPI API (Python 3.12), SQLAlchemy models, Alembic migrations (`backend/alembic/versions`), tests, Dockerfile |
| `frontend/` | Next.js web app (admin console, public profiles), Playwright tests, Dockerfile |
| `docs/schema_postgres.sql`, `docs/ERD.md` | Database schema (PostgreSQL DDL) and entity diagram |
| `docker-compose.yml` | Local all-in-one stack (PostgreSQL + API + web) |
| `docker-compose.prod.yml`, `deploy/` | Production stack (Caddy HTTPS, ClamAV, backups) and backup/restore scripts |
| `backend/.env.example`, `backend/.env.production.example`, `deploy/production.env.example`, `frontend/.env.example` | Environment variable examples (no real values) |
| `references/company-branding/` | Original Sofzenix logo and company QR code; their gold homepage versions are in `frontend/public/branding/` (`python -m scripts.company_branding` recreates them and checks the QR still opens `https://www.sofzenix.com/`) |
| `references/` | Original company branding and fictional sample cards for trying the upload and for the OCR tests (`references/sample-cards/`, made by `python -m scripts.sample_cards`) |
| `docs/` | Administrator setup, Hostinger deployment, testing, API, data model |
| `backend/app/assets/fonts/` | Embedded card fonts with their licences (OFL, Bitstream Vera) |

Not included: secrets, passwords, databases, uploaded files, `node_modules`, Python virtual environments, build
output and test artefacts. The ZIP is built from Git with `python deploy/make_handover_zip.py`, which refuses to
produce an archive containing any of them.

## 2. Install and run locally

Requirements: Python 3.12+, Node.js 20+ (22 recommended), PostgreSQL 16 (or Docker Desktop). About 1 GB RAM for the
backend (OCR peaks around 300 MB while reading a card).

**With Docker (simplest):**
```bash
docker compose up --build          # web http://localhost:3000, API http://localhost:8000
```
The backend image installs the OCR engine and downloads its models during the build
(`python -m app.services.ocr --warm`), so the server never fetches anything at runtime.

**Without Docker:**
```bash
cd backend
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt          # Windows: .venv\Scripts\python ; includes rapidocr + onnxruntime
cp .env.example .env                                          # set DATABASE_URL to your PostgreSQL database
.venv/bin/python -m alembic upgrade head                      # create / upgrade the schema
.venv/bin/python -m app.seed                                  # roles and built-in card templates
.venv/bin/python -m app.admin_cli create-admin --email <email> --name "<name>"   # the administrator (asks for the password)
.venv/bin/python -m app.services.ocr --warm                   # download the OCR models once (about 30 MB)
.venv/bin/python -m uvicorn app.main:app --port 8000

cd ../frontend
cp .env.example .env.local
npm ci
npm run build && npm start                                    # http://localhost:3000
```
`DATABASE_URL` accepts the forms hosting providers give (`postgres://…`, `postgresql://…`) or
`postgresql+psycopg://user:password@host:5432/sofzenix`.

**OCR engine.** RapidOCR (Apache-2.0) runs PaddleOCR PP-OCRv5 detection and English recognition models on ONNX Runtime
(MIT). It is free, works offline and needs no API key. Check it with
`python -m app.services.ocr ../references/sample-cards/kiran-desai-photo-front.png` (prints the text and suggested fields).

## 3. The administrator account

The site has **one administrator** who signs in at `/login` with **email and password** and goes straight to the
dashboard: no verification code or authenticator app. There is no sign-up. Passwords need at least 12 characters
with letters and numbers.

Creating the account on the server, changing or recovering the password and handing over to a new account:
**[`ADMIN_SETUP.md`](ADMIN_SETUP.md)**. The password is typed into a hidden prompt on the server; it is never stored in
the code, the documentation or configuration examples.

## 4. Daily use (admin console, `/admin`)

Menu: **Dashboard · Upload Visiting Card · Manage Clients · QR Codes · Settings · Logout**.

1. **Upload Visiting Card** → choose the card **front** PNG (and the **back** if it has more details) → **Read
   details from card**. Reading takes a few seconds to about half a minute.
2. Check the filled-in fields against the card. Correct anything misread and type anything missing (for example a
   WhatsApp number). "Other text on the card" lists lines that were not placed in a field; add them to Additional
   information only if they should be shown. A QR code already printed on the card is shown for reference only.
   If the card cannot be read, use **Enter details manually**.
3. **Save client** → the record, the original card images and the read text are stored. The unique link and QR
   code exist from this moment.
4. **Publish** → the details become visible to anyone who opens the link or scans the QR. **QR code (PNG)** downloads
   the gold-on-black QR; **Verify QR** checks it with an independent reader.
5. To change details: edit, **Save changes**, **Publish changes**. The link and QR code never change.
6. **Physical visiting card** (on the client's page, after publishing): **Preview Visiting Card** shows the front
   (gold name, designation, company on black) and back (the client's own QR, with "powered by / Sofzenix" in the bottom-left corner). **Download Front (PNG)** /
   **Download Back (PNG)** save 1012 × 638 px, 300 DPI images (85.60 × 53.98 mm); **Download Both Cards** saves a ZIP
   with both PNGs. **Print Visiting Card** opens a print view (front, back or both) and the print dialog: choose
   Scale 100% / Actual size, Margins None, Background graphics on, and the card printer's CR80 card. After changing
   details, **Publish changes** first; the QR on the card stays the same. Test-print one card and scan it before a
   batch: printers differ in colour, and the QR must be printed from the final domain (not a demo address).
7. **Manage Clients**: search by name, company, email or phone; open a client to view, edit, unpublish or delete
   (deleting also removes the stored card images; the link and QR stop working).

## 5. Domain configuration

QR codes encode `PUBLIC_WEB_URL/q/<token>`; the token is permanent, the domain comes from configuration.
**Step-by-step for the official Sofzenix domain on a Hostinger VPS: [`HOSTINGER_DEPLOYMENT.md`](HOSTINGER_DEPLOYMENT.md)**
(where to set it, example value, restart, regenerating cards, verifying with phone scanners, hosting requirements).
With `docker-compose.prod.yml` the only place to set it is `DOMAIN=` in the root `.env` file.
QR codes and cards already downloaded or printed keep the address they were made with; they cannot change.

1. Choose the permanent address, e.g. `https://cards.yourcompany.com`, and point its DNS (A/AAAA or CNAME record) at
   the server or hosting provider.
2. Set on the **backend**: `PUBLIC_WEB_URL=https://cards.yourcompany.com`, `CORS_ORIGINS=https://cards.yourcompany.com`,
   `COOKIE_SECURE=true`. On the **frontend**: `SITE_URL=https://cards.yourcompany.com` and `BACKEND_URL=<API address>`.
3. HTTPS: the production compose stack's Caddy obtains certificates automatically (`deploy/Caddyfile`, `DOMAIN` in
   `deploy/production.env.example`); Render and Vercel issue certificates for custom domains in their dashboards.
4. Restart. Existing QR tokens keep working on the new domain; **QR images and PVC cards made on a temporary or test
   address must be downloaded/exported again** after the switch. Production refuses to publish while
   `PUBLIC_WEB_URL` is not a permanent https domain.
5. Print one card, scan it with several phones (camera app and at least one scanner app: the gold-on-black code is
   inverted), and only then print in volume.

## 6. Database backup and restore

```bash
# backup: custom-format dump, verified, checksummed, old files pruned (BACKUP_RETENTION_DAYS, default 14)
PGHOST=… PGUSER=… PGPASSWORD=… PGDATABASE=sofzenix BACKUP_DIR=/var/backups/sofzenix sh deploy/backup.sh
# restore drill into a NEW database sofzenix_restore (nothing live is touched)
PGHOST=… PGUSER=… PGPASSWORD=… PGDATABASE=sofzenix sh deploy/restore.sh /var/backups/sofzenix/<file>.dump
# restore over the live database: stop the app first
CONFIRM=yes … sh deploy/restore.sh <file>.dump sofzenix
```
The production compose stack runs the backup nightly (`backup` service). Copy dumps off the server
(`BACKUP_UPLOAD_CMD`). Uploaded images: with `STORAGE_BACKEND=database` they are inside the database dump; with
`STORAGE_BACKEND=s3` back up the bucket too (versioning or replication). Managed databases (Render, Neon, Supabase)
also offer their own backups; check the plan.

## 7. Configuration reference (backend)

| Variable | Revised-scope value |
|---|---|
| `APP_ENV` | `production` (permanent) or `demo` (temporary demonstration) |
| `DATABASE_URL` | PostgreSQL 16 |
| `SECRET_KEY` | random, ≥ 32 characters |
| `PUBLIC_WEB_URL`, `CORS_ORIGINS`, `COOKIE_SECURE=true` | the permanent https domain |
| `STORAGE_BACKEND` | `s3` (production, private bucket) or `database` (demo / small installs) |
| `MALWARE_SCANNER=clamav`, `CLAMAV_HOST` | required in production |
| `EMAIL_BACKEND=smtp`, `SMTP_*` | required in production (password-reset emails) |
| `COMMERCE_ENABLED`, `PUBLIC_SIGNUP_ENABLED` | `false` (payment settings are then not required) |
| `PNG_ONLY_IMAGES` | `true` (logos must be PNG; visiting card uploads are always PNG) |
| `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` | leave empty; create the administrator with `admin_cli` (`ADMIN_SETUP.md`) |

The backend refuses to start when a required production (or demo) setting is missing and prints the reason.

## 8. Open items for the client

- Final domain and Hostinger hosting (`HOSTINGER_DEPLOYMENT.md`); the website has not been deployed.
- Production SMTP and S3-compatible storage accounts (verified locally with Mailpit and SeaweedFS only).
- Physical PVC test print and scans with several phones (not yet done).
- OCR suggestions must always be reviewed: unusual fonts, low-resolution or photographed cards can be misread.
- The commercial features stay disabled; re-enabling them needs Razorpay credentials and a separate review.

## 9. Maintenance

- **Updates**: replace the application files with the new version, then
  `docker compose -f docker-compose.prod.yml up -d --build`. The `migrate` service applies database migrations
  (`alembic upgrade head`) before the API starts. Take a backup first (section 6).
- **Health**: `docker compose -f docker-compose.prod.yml ps` (all services healthy) and
  `https://<domain>/api/v1/health`. Logs: `docker compose -f docker-compose.prod.yml logs backend --tail 200`.
- **Backups**: check now and then that new dumps appear (`deploy/backup.sh`, nightly) and copy them off the server;
  run the restore drill (section 6) a few times a year.
- **Server**: install Ubuntu security updates regularly and keep Docker up to date; keep ports other than 80/443
  closed.
- **Administrator**: change the password from **Settings** when needed; use **Sign out of all devices** if a device
  is lost (`ADMIN_SETUP.md`).
- **Domain**: choose it once; cards printed with one domain keep that address (`HOSTINGER_DEPLOYMENT.md`).
