# Test and handover report — Sofzenix Smart Digital Identity Platform

Release: 2026-12-17, **Premium MySQL edition**. The premium public website, customer submissions, the Add Client form,
the manual photo editor and the Render deployment configuration. All results were **measured** on MySQL 8.4.13 in
Docker unless marked otherwise. Tests used fictional clients and synthetic sample files only. No live server or live
database was used.

## 1. Delivered features (all tested)

| Area | Features |
|---|---|
| Public website | Homepage (Manrope typeface, scroll animations that respect reduced motion and work without JavaScript), the nine card designs with front and back views, how it works, about (official logo and company QR), contact, privacy; customer submission form |
| Administrator | Password-only sign-in, dashboard, Add Client (manual form), Customer Submissions (view, edit, delete, approve, publish), Manage Clients, QR Codes, Settings, Logout |
| Personal photo | PNG/JPG/JPEG; photo editor (drag, zoom, fit whole photo, reset; nothing cropped or changed automatically, background kept); the original stays private; re-adjustable later |
| Company brochure | PDF/PNG/JPG/JPEG, 2 MB default, preview, replace, remove, View/Download on the public profile, stored unchanged |
| Public profile | Photo, contact details, links, Save Contact (vCard), share, brochure; no sign-in; phone, tablet and desktop |
| QR codes | Permanent token per client, unchanged by edits; scan history kept |
| Physical card | The chosen design, CR80 at 300 DPI, PNG per side, ZIP of both, print view |

Retired at the client's request: visiting card upload with automatic reading (OCR). The OCR engine is not installed in
production; existing card images and records are kept and shown read-only.

## 2. Test results

| Check | Result |
|---|---|
| Production images (512 MB limit each, no swap) against a database restored from `Sofzenix-Premium-MySQL-Database.sql` | started cleanly; browser tests 19 passed, 0 failed (administrator workflow 9, homepage and submissions 8, photo editor 2) |
| Concurrent load (40 visitors + administrator + form submissions) | 5,114 requests in 64 s without pauses, 0 errors; realistic pacing (1 s between pages) 0 server errors |
| Production configuration and Render blueprint (`test_production_config.py`), request limit (`test_concurrency_limit.py`) and related checks | 37 passed |
| Backend tests on MySQL 8.4 (2026-12-17 changes: photo editor, card designs, submissions, MySQL server checks, password-only sign-in, cards, memory limits, QR domain) | 201 + 55 passed (run before this release's production changes, which do not touch these features) |
| Website pictures (`test_marketing_artwork.py`): only Sofzenix branding, official company QR decodes on every picture | 23 passed |
| Empty database file | dumped from a fresh MySQL 8.4.13 database made by the migrations; restored by the restricted user into a new database: tables, columns, character sets, collations, indexes, foreign keys and data identical |
| Dependency vulnerability audit (54 production Python packages, npm production dependencies) | no known vulnerabilities (pip-audit, npm audit) |
| Lint (ruff), TypeScript check, ESLint, production build | passed |
| Page review at 360–2560 px | no horizontal scrolling, broken images or console errors |

## 3. Supported files and limits

| Item | Formats | Limit |
|---|---|---|
| Personal photo | PNG, JPG, JPEG | 5 MB; PNG 16 MP, JPEG 25 MP; original kept privately at most 1600 px, published photo 800 px, no metadata |
| Company brochure | PDF (up to 300 pages), PNG, JPG, JPEG | 2 MB (`BROCHURE_MAX_MB`, 1–20); images up to 40 MP; stored unchanged |

Brochures are refused when they are encrypted, damaged, of another type, or contain scripts, attachments, embedded
media, launch actions or XFA forms. On a VPS every upload is also scanned by ClamAV. On Render there is no ClamAV
(it needs more memory than a 512 MB service has); only the signed-in administrator can upload there. No validation
can guarantee that every file is free of harmful content.

## 4. Database

- **MySQL 8.4 LTS** (tested on 8.4.13), driver PyMySQL. Every table uses InnoDB, utf8mb4 and `utf8mb4_0900_bin`.
- 54 tables; migrations in `backend/alembic/versions` (newest `a2c4e6f8b0d1`). The application creates the tables itself
  on its first start; the separate empty-database file is only for a manual installation.
- Built-in data: 5 roles and 22 card templates (including the nine website card designs). No administrator, clients,
  files, QR codes or passwords.
- The application signs in as a restricted user; production refuses `root`, and refuses an unencrypted connection to
  a database on another network (`ssl_ca` required).
- Uploaded photos and brochures are stored in MySQL and included in every database backup.

## 5. Memory and performance (measured)

Production images, each limited to **512 MB**; exact peaks from the kernel (cgroup `memory.peak`):

| Service | Startup | Idle | Peak |
|---|---|---|---|
| API (FastAPI, one worker) | 125 MB | about 100 MB | 211 MB |
| Website (Next.js) | about 41 MB | about 40 MB | 123 MB |

Workload: every administrator workflow, card PNG/ZIP, photos, brochures, submissions, 40 simultaneous visitors. No
out-of-memory events or restarts; memory settled after each load without growing. Docker images: API 454 MB (999 MB
before the OCR engine was removed), website 320 MB.

Response times depend on CPU: at 0.5 CPU (Render Starter) profile pages took 0.3 s (median); at 0.1 CPU (Render Free)
3.7 s with 10 simultaneous visitors ([`RENDER_DEPLOYMENT.md`](RENDER_DEPLOYMENT.md), section 7).

## 6. Known limitations

- Render Free services sleep when idle (about a minute to wake) and have 0.1 CPU: slow under several visitors.
  Starter is recommended.
- File links handed to visitors are signed and expire after one hour.
- Replaced photos and brochures stay stored while an earlier published version refers to them. Deleting a client
  removes its files.
- Some phone browsers download PDFs instead of showing them; **Download Brochure** always works.
- Not tested here: the production Render services, the external MySQL provider, the domain, HTTPS certificate, SMTP
  mailbox, a physical PVC test print and scans with real phones.

## 7. Production deployment checklist (Render)

- [ ] External MySQL 8.4: database `sofzenix`, restricted user, TLS, daily backups ([`RENDER_DEPLOYMENT.md`](RENDER_DEPLOYMENT.md), section 2)
- [ ] Private GitHub repository; Render Blueprint applied; plan chosen
- [ ] `DATABASE_URL` (with `ssl_ca`), `PUBLIC_WEB_URL`, `CORS_ORIGINS`, SMTP, `BACKEND_URL`, `SITE_URL` set
- [ ] Custom domain added to the website service; HTTPS active
- [ ] Administrator created with `python -m app.admin_cli create-admin`; sign-in works
- [ ] `/api/v1/health` answers `"status":"ok"`
- [ ] Sample client: publish, QR shows `https://<domain>/q/…`, phone scan opens the profile; sample client deleted
- [ ] Database backup made and a restore tested
- [ ] One PVC test card printed and scanned with several phones before printing a batch
