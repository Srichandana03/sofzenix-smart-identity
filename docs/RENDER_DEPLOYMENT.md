# Render deployment guide — Sofzenix Smart Digital Identity Platform (MySQL 8.4)

This guide deploys the platform from a GitHub repository to Render with an external MySQL 8.4 database. It uses
`render.yaml` (a Render Blueprint) in the repository root. For a single server (VPS) with Docker Compose, see
`docs/PRODUCTION_DEPLOYMENT.md` instead.

```
Visitors ── https://cards.example.com ──> sofzenix-web (Next.js, Render) ── /api/v1/* ──> sofzenix-api (FastAPI, Render)
                                                                                              │  TLS
                                                                                              v
                                                                                 External MySQL 8.4 (sofzenix)
```

The browser talks only to the website address. The website forwards `/api/v1/*` to the API service, so sign-in
cookies belong to the website's own domain (`Secure`, `HttpOnly`, `SameSite=Lax`).

## 1. What you need

| Item | Notes |
|---|---|
| GitHub account | A **private** repository for the code. |
| Render account | Two web services (Docker). |
| MySQL 8.4 server | Render has no managed MySQL: use an external provider (section 2). |
| Domain name | The permanent address printed in every QR code, e.g. `cards.sofzenix.com`. |
| SMTP mailbox | For "Forgot password?" links and contact messages (any provider: the company mailbox works). |

## 2. External MySQL database

Requirements:

- MySQL **8.4** (8.0 also works; the application is tested on 8.4). MySQL-compatible engines such as Vitess or TiDB
  are not supported (the application uses foreign keys, `GET_LOCK` and row locks).
- An empty database `sofzenix` (character set `utf8mb4`). The application creates every table itself.
- A dedicated application user with rights on that database only. Never use `root` or the provider's admin user
  (the application refuses to start with `root`):

  ```sql
  CREATE DATABASE sofzenix CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
  CREATE USER 'sofzenix_app'@'%' IDENTIFIED BY '<long random password>' REQUIRE SSL;
  GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, DROP, REFERENCES, LOCK TABLES
    ON sofzenix.* TO 'sofzenix_app'@'%';
  ```

- **TLS** (encrypted connection). The application refuses a database on another network without `ssl_ca`:
  - if the provider's certificate is signed by a public authority, use the system bundle:
    `ssl_ca=/etc/ssl/certs/ca-certificates.crt`;
  - if the provider gives you its own CA file (AWS RDS, Aiven, DigitalOcean), add it in Render as a **Secret File**
    named `mysql-ca.pem` on the `sofzenix-api` service and use `ssl_ca=/etc/secrets/mysql-ca.pem`.
- Network access from Render: allow Render's outbound addresses for your region (shown in the Render dashboard under
  the service's *Connect → Outbound*), or the provider's "allow all" with TLS and a strong password.
- `max_allowed_packet` of at least 16 MB (8.4 default: 64 MB): photos and brochures are stored in the database.
- Automatic daily backups at the provider, plus your own dumps (section 8).
- Connections: one API instance uses at most 10 (`DB_POOL_SIZE=5` + `DB_MAX_OVERFLOW=5`).
- Size: the database starts below 2 MB; each client adds about 0.1–0.3 MB with a photo, plus the brochure (at most
  2 MB). 1 GB holds several thousand clients.

Provider examples (check each provider's current plans and prices before choosing; prices change):

| Provider | MySQL | Notes |
|---|---|---|
| Aiven for MySQL | 8.x | Has a free plan with small storage, suitable for a start; paid plans add backups history and support. CA file. |
| AWS RDS for MySQL | 8.4 | Free tier for 12 months on new AWS accounts, then paid. Choose the Singapore or Mumbai region. CA file. |
| DigitalOcean Managed MySQL | 8.x | Paid (smallest plan about USD 15 per month). Daily backups included. CA file. |
| Your own VPS | 8.4 | `docker-compose.prod.yml` already runs MySQL 8.4; expose it only over TLS to Render. |

The `DATABASE_URL` then reads:

```
mysql+pymysql://sofzenix_app:<password>@<host>:<port>/sofzenix?charset=utf8mb4&ssl_ca=/etc/secrets/mysql-ca.pem
```

URL-encode special characters in the password (`@` → `%40`, `:` → `%3A`, `/` → `%2F`, `#` → `%23`).

## 3. Put the code on GitHub

```bash
git remote add origin git@github.com:<account>/sofzenix-smart-identity.git
git push -u origin main
```

Keep the repository private. No `.env` file, password or database is in the repository (`.gitignore`).

## 4. Create the services on Render

1. Render dashboard → **New → Blueprint** → connect GitHub → choose the repository. Render reads `render.yaml` and
   shows two services, `sofzenix-api` and `sofzenix-web`, with their plans. Nothing is charged before you confirm.
2. Fill in the values Render asks for:

   | Service | Variable | Value |
   |---|---|---|
   | sofzenix-api | `DATABASE_URL` | from section 2 |
   | sofzenix-api | `PUBLIC_WEB_URL` | `https://cards.sofzenix.com` (your permanent domain, no trailing slash) |
   | sofzenix-api | `CORS_ORIGINS` | the same as `PUBLIC_WEB_URL` |
   | sofzenix-api | `EMAIL_FROM`, `SUPPORT_EMAIL`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` | your mailbox |
   | sofzenix-web | `BACKEND_URL` | the API's address, e.g. `https://sofzenix-api.onrender.com` |
   | sofzenix-web | `SITE_URL` | the same as `PUBLIC_WEB_URL` |

   `SECRET_KEY` is generated by Render. Do not set `SEED_ADMIN_PASSWORD`.
3. Apply. The API starts, creates the tables and the base data (roles and card designs) in the empty database, and
   reports healthy at `/api/v1/health`. Every later start applies new migrations the same way (`RUN_MIGRATIONS=1`).
4. Custom domain: `sofzenix-web` → **Settings → Custom Domains** → add `cards.sofzenix.com` and create the DNS
   record Render shows. Render issues the HTTPS certificate. Do this before printing any card: QR codes contain
   `PUBLIC_WEB_URL`, and the printing screens refuse temporary addresses such as `*.onrender.com`.

`BACKEND_URL` is read when the website is built: after changing it, use **Manual Deploy → Clear build cache & deploy**
on `sofzenix-web`.

## 5. Create the administrator (once)

There is no default administrator and no default password. Create the account from a trusted computer that has
Docker and the repository, connecting to the production database (the password is asked for twice and never shown):

```bash
docker build -t sofzenix-backend ./backend
docker run --rm -it -e APP_ENV=production -e DATABASE_URL='<the DATABASE_URL from section 2>' \
  -v /path/to/mysql-ca.pem:/etc/secrets/mysql-ca.pem:ro \
  sofzenix-backend python -m app.admin_cli create-admin --email <administrator email> --name "<full name>"
```

(On a paid Render plan the same `python -m app.admin_cli create-admin …` command can be run in the service's
**Shell** tab instead.) Other commands, such as `set-password`, are listed in `docs/ADMIN_SETUP.md`.

## 6. Check the deployment

1. `https://cards.sofzenix.com` shows the website; `https://<api>.onrender.com/api/v1/health` returns `"status": "ok"`.
2. Sign in at `https://cards.sofzenix.com/login`.
3. Add a client, publish, open the QR code with a phone: it opens `https://cards.sofzenix.com/q/…`.
4. Download the visiting card PNG. Delete the test client afterwards if it is not real.

## 7. Memory (512 MB per service)

Measured on this release with the production images, each container limited to 512 MB (no swap), against MySQL 8.4.
Memory is the kernel's exact high-water mark for each container (cgroup `memory.peak`):

| Service | Startup | Idle | Peak | Workload |
|---|---|---|---|---|
| sofzenix-api | 125 MB | about 100 MB | 211 MB | every administrator workflow (Add Client, photo upload and crop, brochure upload and download, publishing, QR, card PNG and ZIP, submissions review), 40 simultaneous visitors plus the administrator, form submissions |
| sofzenix-web | about 41 MB | about 40 MB | 123 MB | the same |

No out-of-memory events, no restarts, and memory returned to 130–150 MB (API) and 65–75 MB (website) after each load
without growing from one run to the next. Both services fit in 512 MB with a wide margin (peak under half the limit).

**CPU is the limit, not memory.** Response times measured with 10 simultaneous visitors and the administrator working:

| CPU per service | Profile page / QR scan (median, 95th percentile) | Card PNG, photo crop (median) |
|---|---|---|
| 0.5 CPU (Render Starter) | 0.3 s / 0.15 s (under 1.1 s) | 0.2 s, 0.5 s |
| 0.1 CPU (Render Free) | 3.7 s / 1.7 s (up to 9 s) | 2.9 s, 10 s |

Free works, but pages are slow when several people visit at once. Starter is recommended for production.

The API lets at most `DB_POOL_SIZE + DB_MAX_OVERFLOW` (10) requests run at once and queues the rest, so the database
connection pool can never be exhausted; under 40 visitors without pauses it served about 70 requests per second with
no errors.

## 8. Backups and restoring

- Turn on the provider's automatic daily backups and point-in-time recovery if offered.
- Also keep your own copies. From a trusted computer (MySQL 8.4 client tools):

  ```bash
  mysqldump --single-transaction --hex-blob --routines --triggers --set-gtid-purged=OFF \
    --ssl-ca=mysql-ca.pem -h <host> -P <port> -u sofzenix_app -p sofzenix | gzip > sofzenix-$(date +%F).sql.gz
  ```

  `--hex-blob` keeps photos and brochures intact. Store the files outside the server, encrypted.
- Restore into an empty database (test restores into a separate database first):

  ```bash
  gunzip -c sofzenix-2026-01-31.sql.gz | mysql --ssl-ca=mysql-ca.pem -h <host> -P <port> -u <admin user> -p sofzenix_restore
  ```

  Point `DATABASE_URL` at the restored database only after checking it. `deploy/backup.sh` and `deploy/restore.sh`
  do the same on a VPS installation.

## 9. Updating

Push to the branch Render deploys (`main`). Render rebuilds both services; the API applies new database migrations
when it starts. Client QR codes never change. To roll back, redeploy the previous commit from the Render dashboard
(database migrations are additive; restore a backup only if a release notes says so).

## 10. Plans and limits

- Render **Free** web services sleep after 15 minutes without visitors and need about a minute to wake up: the first
  QR scan after a quiet period waits. Free instances share a monthly allowance of hours. For a business card that
  must open at once, the **Starter** plan (paid, same 512 MB, always on) is recommended for both services.
- Uploads have no ClamAV scan on Render (ClamAV needs more than 1 GB of memory). Only the signed-in administrator can
  upload; photos are decoded and re-encoded, brochures must pass a structural PDF/PNG/JPEG check, and files are only
  ever offered as downloads. The VPS installation (`docker-compose.prod.yml`) keeps ClamAV.
- Card upload and automatic reading (OCR) are retired and not installed. To bring them back:
  `pip install -r backend/requirements-ocr.txt`, `python -m app.services.ocr --warm`, `CARD_UPLOAD_ENABLED=true`
  (needs about 300 MB more memory).
