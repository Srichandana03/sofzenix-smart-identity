# REST API

Generated from the OpenAPI schema by `python -m scripts.api_docs`; do not edit by hand.
48 operations.
All paths are under `/api/v1`; the website calls them on its own origin and Next.js forwards them to the API. Errors are `{"detail": ...}` with standard status codes. Administrator endpoints need the administrator session (email + password sign-in, cookie or bearer token); cookie-authenticated writes need `X-CSRF-Token` equal to the `sfx_csrf` cookie. Public endpoints need no sign-in and return only published details. Interactive docs (development only): `http://localhost:8000/api/v1/docs`.

## Administrator: clients, uploads, OCR, QR codes, visiting cards

| Method | Path | Summary |
|---|---|---|
| GET | `/admin/identities` | List Identities |
| POST | `/admin/identities` | Create Identity |
| POST | `/admin/identities/brochures` | Upload Brochure |
| POST | `/admin/identities/card-images` | Upload Card Image |
| POST | `/admin/identities/extract` | Extract |
| POST | `/admin/identities/photos` | Upload Photo |
| GET | `/admin/identities/stats` | Stats |
| GET | `/admin/identities/upload-limits` | Upload Limits |
| DELETE | `/admin/identities/{identity_id}` | Delete Identity |
| GET | `/admin/identities/{identity_id}` | Get Identity |
| PUT | `/admin/identities/{identity_id}` | Update Identity |
| POST | `/admin/identities/{identity_id}/activate` | Activate |
| GET | `/admin/identities/{identity_id}/card` | Card File |
| POST | `/admin/identities/{identity_id}/deactivate` | Deactivate |
| GET | `/admin/identities/{identity_id}/preview` | Preview |
| POST | `/admin/identities/{identity_id}/publish` | Publish |
| GET | `/admin/identities/{identity_id}/qr-check` | Qr Check |
| GET | `/admin/identities/{identity_id}/qr.png` | Qr Download |
| POST | `/admin/identities/{identity_id}/unpublish` | Unpublish |
| GET | `/admin/identities/{identity_id}/visiting-card` | Visiting Card |
| GET | `/admin/identities/{identity_id}/visiting-card/check` | Visiting Card Check |

## Administrator: customer submissions

| Method | Path | Summary |
|---|---|---|
| GET | `/admin/submissions` | List Submissions |
| GET | `/admin/submissions/new-count` | New Count |
| DELETE | `/admin/submissions/{submission_id}` | Delete Submission |
| GET | `/admin/submissions/{submission_id}` | Get Submission |
| PUT | `/admin/submissions/{submission_id}` | Save Submission |
| POST | `/admin/submissions/{submission_id}/approve` | Approve |
| POST | `/admin/submissions/{submission_id}/status` | Set Status |

## Website form (no sign-in; answers only with a reference number)

| Method | Path | Summary |
|---|---|---|
| GET | `/public/submission-form` | Submission Form |
| POST | `/public/submissions` | Submit |

## Public profiles and QR codes (no sign-in)

| Method | Path | Summary |
|---|---|---|
| GET | `/public/profiles/{slug}` | Public Profile |
| POST | `/public/profiles/{slug}/events` | Record Event |
| GET | `/public/profiles/{slug}/meta` | Public Meta |
| GET | `/public/profiles/{slug}/vcard` | Download Vcard |
| GET | `/public/qr/{token}` | Resolve Qr |
| GET | `/public/qr/{token}/image` | Qr Image |

## Administrator sign-in and account

| Method | Path | Summary |
|---|---|---|
| POST | `/auth/change-password` | Change Password |
| POST | `/auth/forgot-password` | Forgot Password |
| POST | `/auth/login` | Login |
| POST | `/auth/logout` | Logout |
| POST | `/auth/logout-all` | Logout All |
| GET | `/auth/me` | Me |
| PATCH | `/auth/me` | Update Me |
| POST | `/auth/refresh` | Refresh |
| POST | `/auth/reset-password` | Reset Password |

## Files (signed links)

| Method | Path | Summary |
|---|---|---|
| GET | `/media/{asset_id}` | Media |
| GET | `/media/{asset_id}/url` | Media Url |

## Health

| Method | Path | Summary |
|---|---|---|
| GET | `/health` | Health |
