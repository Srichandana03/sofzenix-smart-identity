# QR code configuration guide — Sofzenix Smart Digital Identity Platform

## 1. How permanent QR codes work

Every client gets a random, permanent QR identifier (the **token**) when the client is first saved. It is stored in
the database (`qr_codes.token`). A client's QR code contains only:

```
<PUBLIC_WEB_URL>/q/<token>          e.g.  https://cards.example.com/q/Xy7Kq2...
```

When someone scans it, the website looks up the token and shows that client's **currently published** details.
Each scan is recorded for the dashboard statistics.

**Editing a client never changes the token.** Changing the name, phone, address, photo or brochure, and publishing
again, only changes what the same address shows. Printed cards therefore never need reprinting after a detail
changes. Unpublishing or deactivating a client makes the address show "Profile not available" until you publish or reactivate
again, but the token stays the same. Deleting the client removes the token permanently.

## 2. The address part comes from one setting: `PUBLIC_WEB_URL`

The part before `/q/` is **not stored in the database** and not written in the source code. It comes from the
`PUBLIC_WEB_URL` setting each time a QR image, card or link is produced. With `docker-compose.prod.yml` you set it in
exactly one place, `DOMAIN=` in the root `.env` file, and the compose file builds `PUBLIC_WEB_URL=https://<DOMAIN>`.

The same setting is used for:

- the client's public link (`/p/<name>`);
- **QR code (PNG)**;
- the back of the physical card (preview, **Download Back (PNG)**, **Download Both Cards**, **Print Visiting Card**);
- **Verify QR**.

## 3. Set the final public URL before generating production QR codes

1. Choose the permanent domain once, for example `cards.sofzenix.com`. The examples in this guide use placeholders.
2. Point its DNS A record (and AAAA for IPv6) at the server.
3. Set `DOMAIN=cards.sofzenix.com` in `.env` (without `https://`) and start or restart the stack
   ([`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md)).
4. Only then download QR images and print cards.

In production, the backend refuses to start when `PUBLIC_WEB_URL` would make QR codes that stop working. This covers
an address that:

- is not `https://`;
- is `localhost` or a local/test name (`.local`, `.test`, `.lan`, …);
- is an IP address, including private ones (`192.168.x.x`, `10.x.x.x`);
- has no domain (`https://sofzenix`);
- contains a path, query or password.

Local development may use `http://localhost:3000` or a LAN address for testing. The card preview then warns
"Do not print final cards with this address".

## 4. Why changing the domain affects printed QR codes

A printed or downloaded QR code is a picture of the full address it was made with. If the domain changes later:

- the tokens stay the same, and every **new** download uses the new domain;
- cards and PNG files made earlier still contain the **old** domain. They keep working only while the old domain
  still points at this website.

Choose the final domain once. If you must move, keep the old domain pointing at the server (or redirect
`https://<old domain>/q/*` to `https://<new domain>/q/*`) for as long as old cards are in circulation.

## 5. Keep existing QR tokens when moving the database

Tokens live in the database, so a normal MySQL backup and restore keeps every client's ID, link name, QR token
and scan history ([`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md), section 10):

1. Back up the old database with `deploy/backup.sh` (a `mysqldump` of the whole database).
2. Restore it into the new server's MySQL with `deploy/restore.sh`.
3. Start the new version. `alembic upgrade head` (run automatically) only adds new columns and keeps existing rows.
4. Keep the same domain (`DOMAIN`), so cards already printed keep working.

Do **not** re-create clients by uploading their cards again on a new installation if cards with the old QR codes are
already printed: that creates new tokens.

## 6. Verify QR destinations before printing

1. On the client's page, the **QR resolver URL** must read `https://<your domain>/q/…`.
2. **Preview Visiting Card**: the green line under the preview must read "QR on the back decoded by an independent
   reader: https://<your domain>/q/…". **Verify QR** does the same for the plain QR download.
3. Show the downloaded back PNG on a screen, or print one test card. Scan it with an iPhone camera, an Android camera
   and Google Lens. The pop-up must show your domain, and tapping it must open the client's page over HTTPS (padlock).
4. Only then print in volume ([`../PHYSICAL_PVC_TESTING_CHECKLIST.md`](../PHYSICAL_PVC_TESTING_CHECKLIST.md)).
