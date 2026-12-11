# Official domain and Hostinger hosting — Sofzenix Smart Digital Identity Platform

This guide is for the person hosting the final website (Sathish sir). Nothing has been deployed, and no domain has
been bought or configured by the developers. `verify.sofzenix.com` below is an **example only**: use the domain
you actually set up on Hostinger.

## 1. How QR addresses work

Every client has a permanent, random QR identifier (the *token*) stored in the database. A QR code contains:

```
<your official address>/q/<token>        e.g.  https://verify.sofzenix.com/q/Xy7Kq2...
```

The address part comes from **one setting**, `PUBLIC_WEB_URL`. It is not stored in the database and not written in the
source code. The same setting builds the client's public link (`/p/<name>`), the **QR code (PNG)** download, the back
of the physical visiting card (preview, **Download Back (PNG)**, **Download Both Cards**, **Print Visiting Card**) and
the QR check.

Phone cameras and Google Lens show the address that is **inside** the QR code. Once `PUBLIC_WEB_URL` is your Sofzenix
domain, they show `verify.sofzenix.com/q/…` instead of a local IP address such as `192.168.31.151:3000`.

> **Already-printed or already-downloaded QR codes never change.** A QR code is a picture of the address it was made
> with. Cards or PNG files made before you set the final domain (for example on the local demo's IP address) keep
> pointing at that old address and stop working when it goes away. After setting the final domain, download and print
> the cards again. Changing the domain *later* has the same effect on cards printed with the earlier domain, so choose
> the final domain once.

## 2. What to host (requirements)

The application is a Python API (FastAPI, with the offline OCR engine), a Next.js website, PostgreSQL and ClamAV
(scans uploads), all started together with Docker. It needs a server that can run Docker:

| Need | Recommendation |
|---|---|
| Hostinger product | A **VPS** (KVM plan) with Ubuntu 22.04/24.04 LTS. Shared web hosting and website-builder plans cannot run this application (no Docker, Python API, PostgreSQL or background services). |
| Memory / CPU / disk | **8 GB RAM recommended** (4 GB minimum with `WEB_CONCURRENCY=2`; ClamAV alone uses about 1.2 GB, OCR about 300 MB per worker while reading a card); 2+ vCPU; 40 GB+ disk. |
| Software | Docker Engine with the Compose plugin (Hostinger offers an Ubuntu-with-Docker VPS template, or install Docker yourself). |
| Network | Ports **80 and 443** open to the internet (HTTPS certificates are obtained automatically). Do not open the database port. |
| Domain / DNS | An **A record** for your chosen name (e.g. `verify` under `sofzenix.com`) pointing to the VPS IP address (plus AAAA if the VPS has IPv6). |
| Email (SMTP) | A mailbox for system emails (password-reset links), e.g. the email account of your domain. The production checks refuse to start without SMTP. |
| HTTPS | Automatic: the included Caddy server gets and renews a free Let's Encrypt certificate once DNS points to the VPS. Caddy also redirects `www.<DOMAIN>`; without a DNS record for that name it only logs certificate errors for it, which is harmless. |

## 3. Install with the official domain (first time)

On the VPS, in the unzipped project folder:

1. **Domain settings** — copy `deploy/production.env.example` to `.env` (in the project root) and set:
   ```
   DOMAIN=verify.sofzenix.com          # your official address, WITHOUT https://
   ACME_EMAIL=you@sofzenix.com         # certificate expiry notices
   POSTGRES_PASSWORD=<long random password>
   WEB_CONCURRENCY=2
   ```
   The compose file turns `DOMAIN` into `PUBLIC_WEB_URL=https://verify.sofzenix.com` (QR codes and links),
   `CORS_ORIGINS`, the website's `SITE_URL`, and the HTTPS certificate. This is the only place the domain is set.
2. **Application settings** — copy `backend/.env.production.example` to `backend/.env.production` and fill in
   `SECRET_KEY` (the command is in the file), the SMTP mailbox (`SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`,
   `EMAIL_FROM`). Leave `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` empty (step 4). Card images are stored in
   PostgreSQL (`STORAGE_BACKEND=database`), so no extra storage service is needed. Keep both files private
   (`chmod 600 .env backend/.env.production`).
3. **Start**:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml ps          # all services "healthy" after a few minutes (ClamAV is slowest)
   ```
   The backend refuses to start if the domain setting is unsafe (see section 6) and prints the reason in
   `docker compose -f docker-compose.prod.yml logs backend`.
4. **Create the administrator** (the password is typed into a hidden prompt, at least 12 characters):
   ```bash
   docker compose -f docker-compose.prod.yml exec backend \
     python -m app.admin_cli create-admin --email <administrator email> --name "<full name>"
   ```
   Then open `https://verify.sofzenix.com/login` and sign in with that email and password: the dashboard opens
   directly (no verification code). More: [`ADMIN_SETUP.md`](ADMIN_SETUP.md).

The new installation starts empty. Clients entered on the developers' local demo (a separate SQLite test database) are
**not** carried over automatically: upload those cards again on the live site. Between PostgreSQL installations, a
backup/restore (`docs/HANDOVER.md` section 6) keeps every client's identifier, link name and QR token; only the
address part follows the new `DOMAIN`.

## 4. Changing the domain later

1. Point the new name's DNS A record to the VPS.
2. Change `DOMAIN=` in `.env`.
3. Apply it and restart (the website is rebuilt because its canonical address is built in):
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
No database change is needed: every client keeps its identifier, link name and QR token. All **new** downloads use
the new domain; cards printed with the old domain keep the old address (section 1).

## 5. Regenerate the visiting cards with the final domain

Cards and QR images are generated each time they are downloaded; nothing is cached. For each client:
**Manage Clients** → open the client → **Download Both Cards** (or **Download Back (PNG)** / **Print Visiting Card**),
and **QR code (PNG)** for the plain QR. The **Dashboard** shows the address QR codes currently use ("Open at …"). Delete
or stop using any card files made before.

## 6. Verify that phones show the Sofzenix address

1. On the client's page, the **QR resolver URL** row must read `https://verify.sofzenix.com/q/…`.
2. **Preview Visiting Card**: the line under the preview must read "QR on the back decoded by an independent reader:
   https://verify.sofzenix.com/q/…" (green). **Verify QR** next to the QR does the same for the QR download.
3. Show the downloaded back PNG on a screen (or print one test card) and scan it with an iPhone camera, an Android
   camera and Google Lens. The pop-up must show `verify.sofzenix.com`; tapping it must open the client's page with the
   padlock (HTTPS) in the address bar.
4. Only then print in volume.

The production checks (`Settings.production_problems`) refuse to start when `PUBLIC_WEB_URL` is not `https://`, is
`localhost` or a local/test name (`.local`, `.test`, `.lan`, …), is an IP address (including private ones such as
`192.168.x.x` or `10.x.x.x`), has no domain (`https://sofzenix`), or is not a bare origin (a path, query or password
in it). Local development keeps working with `http://localhost:3000` or a LAN address such as
`http://192.168.31.151:3000` (`APP_ENV=development`). Such temporary addresses are for testing only: the card preview
check still says "Do not print final cards with this address", and QR codes made with them stop working when that
address goes away.
