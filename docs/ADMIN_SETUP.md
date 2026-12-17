# Administrator setup — Sofzenix Smart Digital Identity Platform

The website has **exactly one administrator account**. There is no sign-up page and no staff accounts. The
administrator signs in with **email and password only**: no verification code, no authenticator app, no recovery
codes.

## Sign-in

1. Open `https://<your domain>/login`.
2. Enter the administrator email and password.
3. Click **Sign in**: the dashboard opens directly.

**Logout** (bottom of the menu) ends the session on that device. **Settings → Sign out of all devices** ends every
session.

## Password rules

- At least **12 characters**, with letters and numbers (at most 128).
- This applies to every way of setting the administrator password: creating the account, **Settings → Change
  password**, the emailed **Forgot password?** link, and the `set-password` command.
- The password is stored only as an Argon2id hash. It is never written to the source code, to configuration
  examples, to logs or to this documentation.

Because there is no second sign-in step, choose a long password that is not used anywhere else, and keep it in a
password manager.

## Create the administrator on the production server (first time)

Do this once after the first start (`docs/PRODUCTION_DEPLOYMENT.md`, section 6). The command asks for the password twice
and does not show it while you type, so it does not end up in the shell history:

```bash
docker compose -f docker-compose.prod.yml exec backend \
  python -m app.admin_cli create-admin --email <administrator email> --name "<full name>"
```

Leave `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD` empty in `backend/.env.production` (recommended). If you use them
instead, the migrate step creates the administrator from them **only when no administrator exists yet**. Remove the
password from the file after the first start.

Without Docker, run the same command from the `backend` folder with the virtual environment's Python
(`.venv/bin/python -m app.admin_cli …`).

## Other administrator commands

```bash
python -m app.admin_cli set-password --email <administrator email>      # new password; signs out every session
python -m app.admin_cli create-admin --email <new email> --name "<name>" --replace
                                                                        # hand over to a new account: the old one
                                                                        # loses access and is signed out
python -m app.admin_cli list-admins
```

`create-admin` refuses to create a second administrator; `--replace` is the only way to change the account. With
Docker, prefix each command with `docker compose -f docker-compose.prod.yml exec backend`.

**Forgot password?** on the sign-in page emails a reset link (valid for a limited time). It needs working SMTP
settings (`SMTP_*` in `backend/.env.production`). Without email access, use `set-password` on the server.

## Security protections that stay in place

- Argon2id password hashing; the same error for a wrong email or a wrong password.
- Sign-in rate limits per address and per account (brute-force protection), returning HTTP 429.
- Short-lived access tokens (15 minutes) tied to a server-side session, rotating refresh tokens (a reused refresh
  token signs the session out), and session revocation on logout, password change and account replacement.
- CSRF protection for every change made from the browser; `Secure`, `HttpOnly` cookies over HTTPS in production.
- Production refuses to start without HTTPS (`COOKIE_SECURE=true`, an `https://` `PUBLIC_WEB_URL`), a strong
  `SECRET_KEY` or the other required settings.
- Every administrator page and API requires the administrator's session; other visitors get "not authenticated" or
  "not found".
