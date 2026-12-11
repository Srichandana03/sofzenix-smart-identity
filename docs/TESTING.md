# Testing

## Backend (pytest)
```bash
cd backend
.venv/Scripts/python -m pytest -q                 # SQLite in-memory (default)
.venv/Scripts/python -m ruff check .
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/sofzenix_test .venv/Scripts/python -m pytest -q
```
`TEST_DATABASE_URL` points the suite at a disposable PostgreSQL database. Every test drops and recreates all
tables there. On this Windows machine PostgreSQL runs in Docker and the suite runs in a container
(`sh deploy/integration/it.sh test`), with `REQUIRE_TEST_DIALECT=postgresql` so it cannot fall back to SQLite; the
pytest header prints the database in use. CI runs both the SQLite and the PostgreSQL variant.

| File | Covers |
|---|---|
| `test_password_only_admin.py` | Final scope: email + password administrator sign-in without a code step (two-factor routes return 404), wrong password, rate limit, logout, CSRF, replacing the administrator revokes the old login, 12-character administrator passwords on every path (CLI, Settings, reset link), the seed step never adds a second administrator |
| `test_auth.py` | Registration and validation, login errors, email verification, refresh rotation and replay detection, password reset, company registration, admin MFA, TOTP enrolment and replay, suspension, rate limits, security headers |
| `test_profiles.py` | Required fields, unverified submit, unapproved content never public, resume sections CRUD/reorder, field privacy on page/vCard/resume PDF, private grants and revocation, share links, disabled profiles, QR resolver and scan logs, contact events, EXIF stripping, uploaded resume rules, contact form |
| `test_tenancy.py` | Owner isolation, company-admin scope, employee field allow-list, invitations, unapproved company, departures, last admin, CSV/XLSX import, bulk QR export, operator restrictions, admin users pagination and filters |
| `test_cards_pdf.py` | All 14 templates validate and their QR codes decode, CR80 bleed boxes, embedded fonts, sheet imposition, 300-DPI PNG, CMYK, text shrinking, low-res warnings, design flow and immutability, published-content-only printing, privacy change revokes approvals |
| `test_orders.py` | Server quotes, tiers and GST, ignored client prices, foreign designs, mock payment, bad signatures, amount tampering, failed then retry, idempotent webhooks, no printing before payment, full production flow with reprint, snapshot immutability, cancellations and refunds, company bulk orders, simulated revenue, operator claim, backend-computed actions, delivery confirmation and replacement, tracking URL sanitising |
| `test_extended.py` | Resume PDF audiences, resume upload, media delete guard, corporate credit, print batch, CSV reports, data export and deletion, admin notifications |
| `test_signature.py` | Signature black & gold templates (geometry matched to the client reference photos, name font, centring, back layout, long-name overflow, text size/alignment), QR colour styles decoded from the generated PDF, contrast warnings, CR80 double-sided print PDF with bleed and embedded fonts, CMYK, the full profile → print PDF → scan → public page → vCard workflow, QR stability, export and QR-check endpoints, optional branding, LAN/test URL detection and production refusals, page theme and cover privacy, no invented vCard fields, demo seed |
| `test_verification.py` | 31-endpoint authorization sweep, cross-company isolation, staff MFA through the real login (admin and operator), production config refusal, configurable bleed/safe applied to print files, **independent QR decoding** (zxing-cpp on the PNG, the 300-DPI print PNG and the pdfium-rasterised vector PDF) back to the right profile and stable after edits, private-data leakage through API, vCard, PDF and cache headers, public metadata endpoint, admin company list |
| `test_payments_razorpay.py` | **Contract tests** of the real `RazorpayGateway` against a fake Razorpay HTTP API (paths, Basic auth, paise, receipt length, checkout and webhook HMAC schemes, error mapping, network errors -> 502; *not* Razorpay sandbox calls), and payment flows through the mock gateway: missed-callback recovery, scheduled reconciliation, checkout cancel (and cancel that must not lose a real payment), automatic refund of duplicate captures, `payment.authorized` capture, refund webhooks and polling sync, failed refund reverted, reconcile endpoint admin-only, dispatch email tracking details |
| `test_qr_production.py` | QR token uniqueness and format, visiting vs resume destinations, deleted profile -> 404, disabled and suspended profiles never resolve, non-permanent host detection |
| `test_security_hardening.py` | Security hardening, including a sweep over every registered route for its access checks |
| `test_malware_scan.py` | clamd INSTREAM client against a fake clamd: whole stream sent, OK = clean, FOUND = infected, every other reply / no reply / connection refused fails closed; uploads answer 503 and store nothing |
| `test_postgres.py` (PostgreSQL only; skipped on SQLite) | Real server >= 16; every model foreign key (with ON DELETE rule), index and unique constraint exists; hot lookups can use indexes; unique/FK/RESTRICT/CASCADE enforcement; transactional rollback; case-insensitive search; **concurrency**: duplicate sign-ups, checkout callback + retry + webhook racing for one payment, concurrent invoice numbering, concurrent QR scans |
| `integration/` (only with `INTEGRATION=1`, i.e. the Docker stack's `tests` service) | Live local services: ClamAV (EICAR across photo/logo/gallery/cover/resume, clean files, scanner down), Mailpit SMTP (verification and reset mails delivered and followed, outage), SeaweedFS S3 (private bucket, presigned/expired/tampered URLs, authorization, deletion, invoice PDFs) |

## Frontend
```bash
cd frontend
npm run lint && npx tsc --noEmit && npm run build
```

## End-to-end (Playwright)
Prerequisites:
- a backend on :8000 with demo data, for example:
  ```bash
  cd backend
  DATABASE_URL=sqlite:///./e2e.db alembic upgrade head
  DATABASE_URL=sqlite:///./e2e.db python -m app.seed --demo
  DATABASE_URL=sqlite:///./e2e.db STORAGE_DIR=./e2e-storage python -m uvicorn app.main:app --port 8000
  ```
- a frontend on `E2E_BASE_URL` (default http://localhost:3000).

Then run `npm run e2e` (or `npx playwright test --project=desktop`).

Against the Docker stack instead (PostgreSQL, S3, ClamAV, SMTP): `sh deploy/integration/it.sh e2e`. Mailed links are
then read from the Mailpit inbox (`E2E_MAILPIT_URL`) rather than the SQLite outbox.

- **Sign-in.** The final scope (default) signs the administrator in with email and password only
  (`e2e/revised.spec.ts` checks there is no code step). The retained commercial suites (`E2E_COMMERCE=1`) still use
  two-factor staff sign-in; the helpers compute RFC 6238 codes from the dev-only demo secret.
- Specs create uniquely named users and companies, so they can be re-run against the same database.
- They never mutate seed records that other specs rely on.

The final-scope browser tests are in `frontend/e2e/revised.spec.ts`.

## What is not covered by automated tests
- Real Razorpay (Test Mode or live): mock gateway and contract tests only (no keys provided).
- Production SMTP/S3 provider accounts: only local stand-ins (Mailpit, SeaweedFS) are tested.
- Physical card printing and scanning.
- Performance and availability targets.
- A formal WCAG audit.
