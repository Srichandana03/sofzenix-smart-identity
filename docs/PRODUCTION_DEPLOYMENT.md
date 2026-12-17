# Production deployment guide — Sofzenix Smart Digital Identity Platform

This guide is for the person installing the website on their own server. It assumes a Linux VPS with Docker; no
particular hosting company is required (section 2a has the steps for a Hostinger VPS). The database is
**MySQL 8.4 LTS**, run by Docker on the same server. Example names such as `cards.example.com` are placeholders: use
your own domain. To deploy on Render with an external MySQL database instead, see `docs/RENDER_DEPLOYMENT.md`.

## 1. What runs on the server

`docker-compose.prod.yml` starts everything on one server:

| Service | Purpose |
|---|---|
| `caddy` | Web server on ports 80/443; obtains and renews free HTTPS certificates automatically (Let's Encrypt) |
| `frontend` | Next.js website: admin console and public profiles |
| `backend` | FastAPI API |
| `migrate` | One-shot: applies database migrations and built-in data, then exits |
| `db` | MySQL 8.4 (official `mysql:8.4` image); all data, including uploaded card images, photos and brochures (`STORAGE_BACKEND=database`) |
| `clamav` | Scans every upload for known malware |
| `backup` | Nightly `mysqldump` backup with retention |

Only ports 80 and 443 are published. The database is reachable only inside Docker's private network.

## 2. Server requirements

**A VPS (virtual private server) or dedicated server is required.** Ordinary shared web hosting, cPanel/PHP hosting
and website-builder plans cannot run this application: they do not allow Docker, a Python service or background
services. Their bundled "MySQL databases" do not change that, and this release has not been tested on them or on
MariaDB. It is tested with MySQL 8.4 (8.4.13).

| | Minimum | Recommended |
|---|---|---|
| Operating system | Ubuntu Server 22.04 or 24.04 LTS, 64-bit (x86-64) | Ubuntu Server 24.04 LTS |
| Memory (RAM) | 4 GB | 8 GB |
| CPU | 2 vCPU | 4 vCPU |
| Disk | 40 GB SSD | 80 GB SSD |
| Software | Docker Engine 24+ with the Compose plugin v2 | Latest stable Docker |
| Network | Public IPv4 address; ports 80 and 443 open | Plus IPv6 |

The table below explains the memory figures. **Measured** means measured on this release in Docker containers. The
other rows are estimates.

| Component | Memory |
|---|---|
| API worker, idle (measured, 512 MB limit) | about 100 MB |
| API worker, peak (measured: every administrator workflow, card PNG/ZIP, photos, brochures, 40 simultaneous visitors) | 211 MB |
| Website, idle / peak (measured) | about 40 MB / 123 MB |
| ClamAV with signatures loaded (estimate; the main reason for 4 GB) | about 1.2–1.6 GB, briefly more while signatures reload |
| MySQL 8.4 (`MYSQL_BUFFER_POOL=256M`; measured about 500–650 MB in the test container) | about 450–650 MB |
| Caddy (estimate) | about 30–50 MB |

With `WEB_CONCURRENCY=2` the total is about 2–2.5 GB at peak (estimate), so 4 GB is enough and 8 GB is comfortable.
Disk use: Docker images about 1.5 GB (backend 454 MB, website 320 MB, MySQL, ClamAV, Caddy), plus the
database (uploaded files are stored in it) and 14 days of backups.

## 2a. Hostinger VPS

These steps use Hostinger's VPS (KVM) plans; the rest of this guide then applies unchanged. They were written from
the general VPS procedure and **have not been tested on a Hostinger server**. Hostinger's shared, web, cloud and
WordPress hosting plans cannot run this application.

1. Choose a KVM VPS plan with at least **4 GB RAM** (8 GB recommended; see the table above).
2. In hPanel, set the operating system to **Ubuntu 24.04** (plain Ubuntu, or Hostinger's Ubuntu template with Docker
   preinstalled). Set a strong root password or, better, add your SSH key.
3. In hPanel's VPS **Firewall**, allow inbound TCP 22, 80 and 443 (and UDP 443). Do **not** open 3306: MySQL stays
   inside Docker.
4. Domain: in hPanel's **DNS Zone Editor** (or your registrar's DNS), create an **A record** for the chosen name
   pointing to the VPS's IPv4 address shown in hPanel (section 4).
5. Connect with `ssh root@<VPS IP>`, create a normal user with `sudo` rights, and continue with section 3 (skip the
   Docker installation if the template already has Docker: check with `docker compose version`).
6. Hostinger's own "Databases"/MySQL features are not needed and not used: the MySQL server runs in Docker
   (`docker-compose.prod.yml`), which keeps the version (8.4), character set and backups under your control.

## 3. Install Docker (Ubuntu)

```bash
sudo apt update && sudo apt -y upgrade
curl -fsSL https://get.docker.com | sudo sh          # Docker Engine + Compose plugin (official script)
sudo usermod -aG docker $USER && newgrp docker
docker --version && docker compose version
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw allow 443/udp && sudo ufw enable
```

## 4. Domain (DNS)

Create an **A record** for the chosen name (for example `cards` under your domain) pointing to the server's public
IPv4 address. If the server has IPv6, add an **AAAA record** too. Wait until `ping cards.example.com` shows the server's
address. Choose the domain once, because printed QR codes contain it ([`QR_CODE_GUIDE.md`](QR_CODE_GUIDE.md)).

## 5. Configure

Copy the unzipped project folder to the server (for example `/opt/sofzenix`) and run:

```bash
cd /opt/sofzenix
cp deploy/production.env.example .env
cp backend/.env.production.example backend/.env.production
chmod 600 .env backend/.env.production
```

**`.env`** (compose settings):

| Variable | Value |
|---|---|
| `DOMAIN` | the final domain **without** `https://`, e.g. `cards.example.com`. All QR codes and links are built from it |
| `ACME_EMAIL` | an email address for HTTPS certificate notices |
| `MYSQL_PASSWORD` | password of the application's database user `MYSQL_USER` (default `sofzenix_app`), which can use only the `MYSQL_DATABASE` database (default `sofzenix`). A long random value: `openssl rand -base64 32 \| tr -d '/+=' \| cut -c1-32` |
| `MYSQL_ROOT_PASSWORD` | a **different** long random password for the MySQL `root` account (administration only; the application never uses it, and the backend refuses to start with `root`) |
| `MYSQL_BUFFER_POOL` | MySQL cache: `256M` (4 GB server) or `512M` (8 GB server) |
| `WEB_CONCURRENCY` | `2` (API worker processes; use `1` on a 2–3 GB server) |
| `IMAGE_TAG` | a version label such as `v1.0.0`, so a previous version can be restarted (section 13) |

**`backend/.env.production`** (application settings):

| Variable | Value |
|---|---|
| `SECRET_KEY` | `python3 -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `EMAIL_FROM`, `SUPPORT_EMAIL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | the mailbox that sends password-reset emails (for example your domain's email account) |
| `STORAGE_BACKEND` | `database` (keep): files are stored in MySQL and included in its backups |
| `MAX_UPLOAD_MB`, `BROCHURE_MAX_MB` | upload limits (defaults 5 and 2) |
| `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` | leave **empty**: create the administrator with the command in section 6 |

The compose file sets `PUBLIC_WEB_URL=https://<DOMAIN>`, `CORS_ORIGINS`, `COOKIE_SECURE=true`, ClamAV and the database
address (`DATABASE_URL=mysql+pymysql://<MYSQL_USER>:<MYSQL_PASSWORD>@db:3306/<MYSQL_DATABASE>?charset=utf8mb4`)
itself. Use passwords made of letters and digits (the `openssl` command above does that): the password is placed
inside that address. The backend **refuses to start** when a required production setting is missing or unsafe (for example
a short `SECRET_KEY`, missing SMTP, or a domain that is not a permanent `https://` name), and prints the reason in its
log. Never commit or share these two files.

## 6. Start and create the administrator

```bash
docker compose -f docker-compose.prod.yml up -d --build     # first build takes a few minutes
docker compose -f docker-compose.prod.yml ps                # wait until every service is "healthy" (ClamAV ~5 min)
docker compose -f docker-compose.prod.yml exec backend \
  python -m app.admin_cli create-admin --email <administrator email> --name "<full name>"
```

The last command asks for the password twice in a hidden prompt (at least 12 characters, letters and numbers). No
default administrator or password exists. Then open `https://cards.example.com/login` and sign in. Details:
[`ADMIN_SETUP.md`](ADMIN_SETUP.md).

### 6a. How the database is created

On the very first start, with an empty `mysqldata` volume:

1. The `db` container (official MySQL image) creates the database `MYSQL_DATABASE` with utf8mb4, the user
   `MYSQL_USER` with privileges on that database only, and (from `deploy/mysql-init/`) the right for that user to
   use the scratch database `<MYSQL_DATABASE>_restore` for restore drills.
2. The `migrate` service runs `alembic upgrade head`, which creates every table, index, constraint and relationship
   (InnoDB, utf8mb4, case-sensitive `utf8mb4_0900_bin` collation), then adds the built-in data (user roles and the
   card templates). It creates **no** administrator, clients or sample data.
3. On every later start (and after an update) `migrate` applies only migrations that are not yet applied, and the
   built-in data step changes nothing that exists.

**No SQL file has to be imported for a Docker installation.** The separate database package
(`Sofzenix-MySQL-Database.zip`, an empty database made by these same migrations) is only for installing the database
by hand, for example on a MySQL 8.4 server you manage outside this compose file. Its `README.txt` explains how. Never
import it into a database that already holds clients.

**Migrations:** the schema history is in `backend/alembic/versions` (one history for all releases; the newest is
`e7a9c1d3f5b7`, the company brochure). Check the state with
`docker compose -f docker-compose.prod.yml run --rm migrate alembic current`. Future releases add new migration
files; they are applied automatically as described in step 3. MySQL applies each schema change immediately (it cannot
undo half of a migration), so always take a backup before an update (section 12).

The earlier PostgreSQL version of this application held only test data, which is not carried over: start with an
empty MySQL database.

## 7. HTTPS and reverse proxy

Caddy (`deploy/Caddyfile`) is the reverse proxy. It:

- serves `https://<DOMAIN>` with an automatic Let's Encrypt certificate;
- redirects HTTP to HTTPS and `www.<DOMAIN>` to `<DOMAIN>`;
- sends `/api/*` to the API and everything else to the website;
- refuses request bodies larger than 6 MB (`request_body max_size`). If you raise `MAX_UPLOAD_MB` or
  `BROCHURE_MAX_MB` above 5 MB, raise this value too.

Certificates are stored in the `caddy_data` volume and renew automatically. Nothing else is needed, as long as DNS
points to the server and ports 80/443 are open before the first start.

If the server already runs another web server on ports 80/443 (for example Nginx), either:

- stop it; or
- remove the `caddy` service, publish the frontend on `127.0.0.1:3000`, and proxy your domain to it with TLS. The
  website forwards `/api/v1/*` to the API itself. Forward the `Host`, `X-Forwarded-For` and `X-Forwarded-Proto`
  headers, and allow request bodies of at least 6 MB (Nginx: `client_max_body_size 6m;`).

## 8. Persistent data

| Docker volume | Contents | Back up? |
|---|---|---|
| `sofzenix_mysqldata` | the MySQL database: clients, QR tokens, scan history, administrator, uploaded files | **yes** (section 10) |
| `sofzenix_backups` | nightly dumps | copy off the server |
| `sofzenix_caddy_data` | HTTPS certificates | optional (re-issued automatically) |
| `sofzenix_clamav` | malware signatures | no (downloaded again) |

`docker compose down` keeps volumes. **Never run `docker compose down -v`** on the server: it deletes the database.

## 9. Health checks and verification

```bash
docker compose -f docker-compose.prod.yml ps                       # all "healthy"
curl -s https://cards.example.com/api/v1/health                    # {"status":"ok",...}
docker compose -f docker-compose.prod.yml logs backend --tail 100
```

After the first installation, check:

1. The homepage shows the Sofzenix logo and company QR code, with the padlock in the address bar.
2. Sign in as the administrator; the dashboard shows 0 clients.
3. Upload a sample card from `references/sample-cards/`, read it, save and publish it.
4. On the client's page, the **QR resolver URL** starts with `https://<DOMAIN>/q/`. **Preview Visiting Card** shows the
   green "decoded by an independent reader" line with the same address.
5. Scan the QR with a phone: the client's page opens over HTTPS.
6. Add a photo and a brochure, publish, and check **View Brochure** / **Download Brochure** on the phone.
7. Delete the sample client.

## 10. Backups and restoring

- The `backup` service makes a `mysqldump` of the database every night at `BACKUP_HOUR_UTC` (default 20:00 UTC =
  01:30 IST): one consistent snapshot (`--single-transaction`), file contents written as hex (`--hex-blob`),
  gzip-compressed (`<database>-<UTC time>.sql.gz` plus a `.sha256` checksum) and checked before it is kept. It keeps
  `BACKUP_RETENTION_DAYS` (default 14) days. Uploaded files are inside the database, so one dump contains everything.
  The backup container signs in as the application user; the root password is not given to it.
- **Copy the dumps off the server** regularly, for example with `scp` from the `sofzenix_backups` volume or with
  `BACKUP_UPLOAD_CMD`.

```bash
# backup now
docker compose -f docker-compose.prod.yml exec backup sh /usr/local/bin/backup.sh
docker compose -f docker-compose.prod.yml exec backup ls -l /backups

# restore drill: into the scratch database "sofzenix_restore" (the live database is not touched)
docker compose -f docker-compose.prod.yml exec backup sh /usr/local/bin/restore.sh /backups/<file>.sql.gz

# restore over the live database (after a failure): stop the application first
docker compose -f docker-compose.prod.yml stop frontend backend
docker compose -f docker-compose.prod.yml exec -e CONFIRM=yes backup sh /usr/local/bin/restore.sh /backups/<file>.sql.gz sofzenix
docker compose -f docker-compose.prod.yml up -d
```

A dump can also be restored onto a new server (same steps after section 6, before creating clients). Every client
keeps its ID, link, QR token and scan history. Run the restore drill a few times a year.

## 11. Start, stop, restart

```bash
docker compose -f docker-compose.prod.yml up -d          # start (also after a server reboot: restart is automatic)
docker compose -f docker-compose.prod.yml restart backend frontend
docker compose -f docker-compose.prod.yml stop           # stop (data kept)
docker compose -f docker-compose.prod.yml logs -f backend
```

## 12. Updating to a new version

1. Take a backup (section 10) and copy it off the server.
2. Keep the current folder as it is (for example rename it `/opt/sofzenix-previous`), and unzip the new version to
   `/opt/sofzenix`. Copy over `.env` and `backend/.env.production`.
3. Set a new `IMAGE_TAG` (e.g. `v1.1.0`) in `.env`, then run:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
   The `migrate` service applies new database migrations (`alembic upgrade head`) before the API starts. Existing
   clients, QR tokens, scan history and the administrator are kept.
4. Repeat the checks in section 9.

## 13. Rollback

Every version runs `alembic upgrade head` when it starts. An older version does not know the migrations of a newer
one and **refuses to start** on a database that the newer version has upgraded. Choose one of these:

- **Downgrade the database, then start the previous version** (keeps all clients, QR tokens, scans and the
  administrator). Run the downgrade with the **new** version, before switching:
  ```bash
  cd /opt/sofzenix                                       # the NEW version, still in place
  docker compose -f docker-compose.prod.yml stop frontend backend
  docker compose -f docker-compose.prod.yml run --rm migrate alembic downgrade d6f8b0c2e4a5
  docker compose -f docker-compose.prod.yml down          # volumes are kept
  cd /opt/sofzenix-previous && docker compose -f docker-compose.prod.yml up -d
  ```
  Use the newest revision of the **previous** version: the `revision = "..."` value of the newest file in its
  `backend/alembic/versions` (the example `d6f8b0c2e4a5` is the revision before the brochure feature). Downgrading
  removes only what the newer migrations added.
- **Restore the backup taken before the update** (section 10), then start the previous version. Changes made after
  that backup are lost.

## 14. Maintenance

- Install Ubuntu security updates regularly (`sudo apt update && sudo apt upgrade`), and reboot when asked.
- Check now and then that new backups appear, and copy them off the server.
- Keep every port other than 22, 80 and 443 closed. Never publish the MySQL port (3306).
- MySQL administration (rarely needed): `docker compose -f docker-compose.prod.yml exec db mysql -u root -p` (asks for
  `MYSQL_ROOT_PASSWORD`).
- Watch disk space (`df -h`, `docker system df`). `docker image prune` removes old unused images.
