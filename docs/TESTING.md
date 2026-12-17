# Testing

Latest results: [`TEST_AND_HANDOVER_REPORT.md`](TEST_AND_HANDOVER_REPORT.md).

## Backend (pytest)

```bash
cd backend
.venv/bin/python -m pip install -r requirements-dev.txt -c constraints.txt
.venv/bin/python -m pytest -q                 # SQLite in memory (default)
.venv/bin/python -m ruff check .
TEST_DATABASE_URL='mysql+pymysql://user:pass@127.0.0.1:3306/sofzenix_test?charset=utf8mb4' REQUIRE_TEST_DIALECT=mysql \
  .venv/bin/python -m pytest -q
```

`TEST_DATABASE_URL` points the suite at a **disposable** MySQL 8.4 database. The tables are created there once and
emptied before every test, so never point it at a real database. `REQUIRE_TEST_DIALECT=mysql` makes the run fail
instead of falling back to SQLite. On a machine with little memory, run the suite in smaller groups of test files. The OCR tests run the real OCR engine on generated, fictional sample cards
(`scripts/sample_cards.py`); nothing is mocked except where a test checks the manual-entry fallback.

With Docker, `sh deploy/integration/it.sh up` starts a local production-like stack (MySQL 8.4, ClamAV, Mailpit SMTP,
S3 stand-in, Caddy on `127.0.0.1:8088`). `sh deploy/integration/it.sh test` then runs:

- the migration round trip (upgrade, downgrade, upgrade, drift check);
- the full suite on MySQL;
- the live-service tests in `tests/integration`.

### Delivered features

| File | Covers |
|---|---|
| `test_client_cards.py` | Card upload (PNG only, kept byte-for-byte), real OCR on sample cards (rotated, blurred, patterned background, QR on the back), field suggestions never invented, manual entry, saving and publishing |
| `test_physical_cards.py` | Front/back PNG (1012 × 638 px, 300 DPI), both-sides ZIP, print view, QR on the back decoded independently, cards built only from published details |
| `test_profile_photo.py` | Optional photo: formats by content, metadata removed, orientation, size limits, add/replace/remove, QR identity and cards unchanged, unpublished stays private, cleanup |
| `test_company_brochure.py` | Optional brochure: PDF/PNG/JPEG kept byte-for-byte; unsafe, encrypted, damaged and wrong-type files refused; size limit; scoped links; replace/remove/unpublish close old public links; the four photo/brochure combinations; QR identity and cards unchanged; cross-client refusal; cleanup |
| `test_memory_limits.py` | 17 MP card limit and message, manual-entry fallback for larger stored scans, shared processing lock |
| `test_password_only_admin.py` | Email + password sign-in, wrong password, rate limit, logout, CSRF, single administrator, 12-character passwords on every path |
| `test_revised_scope.py` | Delivered scope: switched-off features answer 404, dashboard figures, client management |
| `test_branded_qr_domain.py`, `test_qr_production.py` | QR addresses from `PUBLIC_WEB_URL`, permanent tokens on domain change, production refusal of temporary addresses |
| `test_company_branding.py` | Homepage logo and company QR (decoded) match the originals |
| `test_security_hardening.py`, `test_verification.py` | Access checks on every route, security headers, private-data leakage, production configuration checks |
| `test_malware_scan.py` | ClamAV client: clean, infected and failure cases (uploads refused if the scanner fails) |
| `test_mysql.py` (MySQL only) | Server version, InnoDB/utf8mb4/case-sensitive collation on every table, column types (LONGBLOB, DATETIME(6), MEDIUMTEXT, JSON), foreign keys and delete rules, indexes, constraint enforcement, rollback, concurrency (duplicate sign-ups, payments, invoice numbers, QR scans), Unicode and Indian scripts, case-sensitive QR tokens and links, 20 MB files, microsecond timestamps, refusal of the root account |
| `test_postgres.py` (PostgreSQL only; retained) | The same server checks for the earlier PostgreSQL database |

The other test files cover retained, switched-off code and run with those features enabled in the test settings.

## Frontend

```bash
cd frontend
npm ci
npm run lint && npm run typecheck && npm run build
```

## End-to-end (Playwright)

The tests need a running backend and frontend, and an administrator `admin@sofzenix.local`:

```bash
cd backend
export DATABASE_URL=sqlite:///./e2e.db STORAGE_BACKEND=database
.venv/bin/python -m alembic upgrade head && .venv/bin/python -m app.seed
ADMIN_PASSWORD='<12+ characters>' .venv/bin/python -m app.admin_cli create-admin --email admin@sofzenix.local --name "E2E Admin"
.venv/bin/python -m uvicorn app.main:app --port 8000

cd frontend
npm run build && npm start                 # http://localhost:3000
npx playwright install chromium            # once
E2E_ADMIN_PASSWORD='<same password>' E2E_PYTHON=../backend/.venv/bin/python npm run e2e
```

`e2e/revised.spec.ts` covers:

- upload → OCR → review → save → publish;
- QR download and independent decoding;
- the public profile on desktop and a phone-sized screen;
- photo and brochure add/replace/remove in all four combinations;
- brochure view and download;
- physical card downloads (front, back, ZIP) and print;
- sign-in without a code step, logout, protected pages;
- switched-off features answering "not found".

Screenshots are written to `docs/screenshots/`. Set `E2E_BASE_URL` for a different address.

## Not covered by automated tests

- A physical PVC test print and scans with real phones ([`../PHYSICAL_PVC_TESTING_CHECKLIST.md`](../PHYSICAL_PVC_TESTING_CHECKLIST.md)).
- Your production SMTP provider: only a local stand-in (Mailpit) is tested.
- Your production server and domain (HTTPS certificates, DNS).
- A formal accessibility (WCAG) audit, and load testing beyond the measurements in the report.
