# REST API

Generated from the OpenAPI schema by `python -m scripts.api_docs`; do not edit by hand.
187 operations.
Interactive docs (development only): `http://localhost:8000/api/v1/docs`, schema at `/api/v1/openapi.json`.

All paths are under `/api/v1`. Errors are `{"detail": ...}` with standard status codes (404 for resources that exist but belong to someone else). Cookie-authenticated writes need `X-CSRF-Token` equal to the `sfx_csrf` cookie; bearer tokens are also accepted. Admin endpoints need the administrator session (password sign-in; the /auth/mfa/* routes exist only with COMMERCE_ENABLED=true).

## SRS path mapping

| SRS baseline | Implemented as |
|---|---|
| `POST /profiles/{id}/qr, GET /profiles/{id}/qr` | `POST/GET /profiles/{profile_id}/qr-codes` |
| `GET /qr/{id}/download` | `GET /qr-codes/{qr_id}/download?fmt=png|svg` |
| `PATCH /qr/{id}/status` | `PATCH /qr-codes/{qr_id} {status}` |
| `POST /qr/{id}/replace` | `POST /qr-codes/{qr_id}/replace` |
| `public GET /q/{token}` | `Next.js page /q/{token} -> GET /public/qr/{token} (logs a scan)` |
| `GET/PATCH /companies/{id}` | `GET/PATCH /company (the caller's own company)` |
| `POST /invitations/accept` | `POST /company/invitations/accept` |
| `GET /imports/{id}` | `GET /company/imports/{job_id}` |
| `POST/GET /profiles/{id}/access-grants` | `GET /profiles/{profile_id}/grants (created by approving a request or a share link)` |
| `PATCH /access-requests/{id}` | `POST /access-requests/{request_id}/decision` |
| `DELETE /access-grants/{id}` | `DELETE /grants/{grant_id}` |
| `POST /profiles/{id}/share-link` | `POST /profiles/{profile_id}/share-links` |
| `CRUD profile services/education/...` | `/profiles/{profile_id}/sections/{name}[/{item_id}] (+ /reorder)` |
| `GET /templates/{id}` | `GET /templates (full specs) and /templates/{template_id}/sample` |
| `POST /card-designs, GET/PATCH /card-designs/{id}` | `POST /designs, GET/PATCH /designs/{design_id}` |
| `POST /card-designs/{id}/preview` | `GET /designs/{design_id}/layout and /proof (PDF)` |
| `POST /orders/{id}/payment` | `POST /payments/create-order {order_id}` |
| `POST /orders/{id}/reprint` | `POST /orders/{order_id}/reprint-request (customer), POST /admin/orders/{order_id}/reprint (admin)` |
| `POST /webhooks/razorpay` | `POST /payments/webhook` |

## admin

| Method | Path | Summary |
|---|---|---|
| GET | `/admin/analytics/revenue` | Revenue |
| GET | `/admin/audit-logs` | Audit Logs |
| GET | `/admin/companies` | Companies |
| POST | `/admin/companies/{company_id}/verify` | Verify Company |
| GET | `/admin/dashboard` | Dashboard |
| GET | `/admin/designs/{design_id}` | Admin Design |
| POST | `/admin/designs/{design_id}/review` | Review Design |
| GET | `/admin/operators` | Operators |
| GET | `/admin/order-statuses` | Order Statuses |
| GET | `/admin/orders` | All Orders |
| GET | `/admin/orders/{order_id}` | Admin Order |
| POST | `/admin/orders/{order_id}/authorize-credit` | Authorize Credit |
| POST | `/admin/orders/{order_id}/queue` | Queue |
| POST | `/admin/orders/{order_id}/refund` | Refund |
| POST | `/admin/orders/{order_id}/reprint` | Admin Reprint |
| POST | `/admin/orders/{order_id}/shipment` | Ship |
| POST | `/admin/orders/{order_id}/transition` | Admin Transition |
| GET | `/admin/payments` | Payments |
| GET | `/admin/products` | All Products |
| POST | `/admin/products` | Create Product |
| PATCH | `/admin/products/{product_id}` | Update Product |
| GET | `/admin/profiles/{profile_id}` | Admin Profile |
| POST | `/admin/profiles/{profile_id}/review` | Review Profile |
| POST | `/admin/profiles/{profile_id}/start-review` | Start Profile Review |
| GET | `/admin/refunds` | Refunds |
| GET | `/admin/reports/{kind}.csv` | Report Csv |
| GET | `/admin/reviews/designs` | Design Queue |
| GET | `/admin/reviews/profiles` | Profile Queue |
| GET | `/admin/settings/{key}` | Read Setting |
| PUT | `/admin/settings/{key}` | Write Setting |
| GET | `/admin/shipments` | Shipments |
| POST | `/admin/staff` | Create Staff |
| GET | `/admin/templates` | All Templates |
| POST | `/admin/templates` | Create Template |
| PATCH | `/admin/templates/{template_id}` | Update Template |
| GET | `/admin/users` | Users |
| POST | `/admin/users/{user_id}/roles` | Set Roles |
| POST | `/admin/users/{user_id}/status` | Set User Status |

## admin-identities

| Method | Path | Summary |
|---|---|---|
| GET | `/admin/identities` | List Identities |
| POST | `/admin/identities` | Create Identity |
| POST | `/admin/identities/card-images` | Upload Card Image |
| POST | `/admin/identities/extract` | Extract |
| GET | `/admin/identities/stats` | Stats |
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

## analytics

| Method | Path | Summary |
|---|---|---|
| GET | `/analytics/me` | My Analytics |

## auth

| Method | Path | Summary |
|---|---|---|
| POST | `/auth/change-password` | Change Password |
| POST | `/auth/forgot-password` | Forgot Password |
| POST | `/auth/login` | Login |
| POST | `/auth/logout` | Logout |
| POST | `/auth/logout-all` | Logout All |
| GET | `/auth/me` | Me |
| PATCH | `/auth/me` | Update Me |
| POST | `/auth/me/delete` | Delete My Account |
| GET | `/auth/me/export` | Export My Data |
| POST | `/auth/mfa/enable` | Mfa Enable |
| POST | `/auth/mfa/setup` | Mfa Setup |
| POST | `/auth/mfa/verify` | Mfa Verify |
| POST | `/auth/refresh` | Refresh |
| POST | `/auth/register` | Register |
| POST | `/auth/register-company` | Register Company |
| POST | `/auth/resend-verification` | Resend Verification |
| POST | `/auth/reset-password` | Reset Password |
| POST | `/auth/verify-email` | Verify Email |

## company

| Method | Path | Summary |
|---|---|---|
| GET | `/company` | My Company |
| PATCH | `/company` | Update Company |
| GET | `/company/analytics` | Company Analytics |
| GET | `/company/departments` | Departments |
| POST | `/company/departments` | Add Department |
| DELETE | `/company/departments/{dept_id}` | Delete Department |
| PATCH | `/company/departments/{dept_id}` | Rename Department |
| GET | `/company/imports` | Import Jobs |
| POST | `/company/imports` | Import Preview |
| GET | `/company/imports-template.csv` | Import Template |
| GET | `/company/imports/{job_id}` | Import Job |
| POST | `/company/imports/{job_id}/commit` | Import Commit |
| GET | `/company/invitations` | Invitations |
| POST | `/company/invitations` | Invite |
| POST | `/company/invitations/accept` | Accept Invitation |
| GET | `/company/invitations/lookup/{token}` | Invitation Lookup |
| DELETE | `/company/invitations/{inv_id}` | Revoke Invitation |
| GET | `/company/members` | Members |
| PATCH | `/company/members/{member_id}` | Update Member |
| POST | `/company/members/{member_id}/deactivate` | Deactivate Member |
| GET | `/company/qr-export` | Qr Export |

## designs

| Method | Path | Summary |
|---|---|---|
| GET | `/designs` | List Designs |
| POST | `/designs` | Create Design |
| DELETE | `/designs/{design_id}` | Delete Design |
| GET | `/designs/{design_id}` | Get Design |
| PATCH | `/designs/{design_id}` | Update Design |
| GET | `/designs/{design_id}/export` | Export Design |
| GET | `/designs/{design_id}/layout` | Design Layout Preview |
| GET | `/designs/{design_id}/proof` | Proof |
| POST | `/designs/{design_id}/qr-check` | Qr Check |
| POST | `/designs/{design_id}/reset` | Reset Design |
| POST | `/designs/{design_id}/submit` | Submit Design |
| GET | `/templates` | List Templates |
| GET | `/templates/{template_id}/sample` | Template Sample |

## media

| Method | Path | Summary |
|---|---|---|
| POST | `/media` | Upload |
| DELETE | `/media/{asset_id}` | Delete Media |
| GET | `/media/{asset_id}` | Media |
| GET | `/media/{asset_id}/url` | Media Url |

## notifications

| Method | Path | Summary |
|---|---|---|
| GET | `/notifications` | List Notifications |
| POST | `/notifications/read-all` | Mark All Read |
| POST | `/notifications/{notification_id}/read` | Mark Read |

## orders

| Method | Path | Summary |
|---|---|---|
| GET | `/addresses` | Addresses |
| POST | `/addresses` | Add Address |
| DELETE | `/addresses/{address_id}` | Delete Address |
| GET | `/orders` | List Orders |
| POST | `/orders` | Create Order |
| POST | `/orders/quote` | Order Quote |
| GET | `/orders/{order_id}` | Read Order |
| POST | `/orders/{order_id}/cancel` | Cancel Order |
| POST | `/orders/{order_id}/confirm-delivery` | Confirm Delivery |
| GET | `/orders/{order_id}/invoice` | Invoice |
| POST | `/orders/{order_id}/payment-status` | Refresh Payment Status |
| POST | `/orders/{order_id}/reprint-request` | Reprint Request |
| GET | `/orders/{order_id}/tracking` | Order Tracking |
| POST | `/payments/create-order` | Create Payment |
| POST | `/payments/reconcile` | Reconcile Payments |
| POST | `/payments/verify` | Verify Payment |
| POST | `/payments/webhook` | Webhook |
| POST | `/payments/{gateway_order_id}/cancel` | Cancel Payment |
| POST | `/payments/{gateway_order_id}/simulate` | Simulate Payment |
| GET | `/products` | Products |

## printing

| Method | Path | Summary |
|---|---|---|
| GET | `/printing/batch.pdf` | Batch Pdf |
| GET | `/printing/jobs` | Jobs |
| GET | `/printing/jobs/{job_id}` | Job |
| POST | `/printing/jobs/{job_id}/claim` | Claim |
| POST | `/printing/jobs/{job_id}/qc` | Qc |
| POST | `/printing/jobs/{job_id}/status` | Job Status |
| POST | `/printing/orders/{order_id}/dispatch` | Dispatch |
| POST | `/printing/orders/{order_id}/pack` | Pack |

## profiles

| Method | Path | Summary |
|---|---|---|
| GET | `/profiles` | List Profiles |
| POST | `/profiles` | Create Profile |
| DELETE | `/profiles/{profile_id}` | Delete Profile |
| GET | `/profiles/{profile_id}` | Get Profile |
| PATCH | `/profiles/{profile_id}` | Update Profile |
| GET | `/profiles/{profile_id}/analytics` | Profile Analytics |
| POST | `/profiles/{profile_id}/archive` | Archive Profile |
| GET | `/profiles/{profile_id}/preview` | Preview |
| PATCH | `/profiles/{profile_id}/privacy` | Set Privacy |
| GET | `/profiles/{profile_id}/resume` | Get Resume |
| PUT | `/profiles/{profile_id}/resume` | Put Resume |
| GET | `/profiles/{profile_id}/resume/pdf` | Resume Pdf Preview |
| POST | `/profiles/{profile_id}/resume/upload` | Resume Upload |
| GET | `/profiles/{profile_id}/sections/{name}` | List Section |
| POST | `/profiles/{profile_id}/sections/{name}` | Add Section |
| POST | `/profiles/{profile_id}/sections/{name}/reorder` | Reorder Section |
| DELETE | `/profiles/{profile_id}/sections/{name}/{item_id}` | Delete Section |
| PATCH | `/profiles/{profile_id}/sections/{name}/{item_id}` | Edit Section |
| POST | `/profiles/{profile_id}/submit` | Submit |
| GET | `/profiles/{profile_id}/versions` | Versions |
| PATCH | `/profiles/{profile_id}/visibility` | Set Visibility |
| GET | `/profiles/{profile_id}/visiting-card` | Get Visiting |
| PUT | `/profiles/{profile_id}/visiting-card` | Put Visiting |

## public

| Method | Path | Summary |
|---|---|---|
| POST | `/public/contact` | Contact |
| GET | `/public/profiles/{slug}` | Public Profile |
| POST | `/public/profiles/{slug}/events` | Record Event |
| GET | `/public/profiles/{slug}/meta` | Public Meta |
| GET | `/public/profiles/{slug}/resume` | Download Resume |
| GET | `/public/profiles/{slug}/vcard` | Download Vcard |
| GET | `/public/qr/{token}` | Resolve Qr |
| GET | `/public/qr/{token}/image` | Qr Image |

## sharing

| Method | Path | Summary |
|---|---|---|
| GET | `/access-requests` | My Access Requests |
| POST | `/access-requests/{request_id}/decision` | Decide Access |
| DELETE | `/grants/{grant_id}` | Revoke Grant |
| GET | `/profiles/{profile_id}/grants` | List Grants |
| GET | `/profiles/{profile_id}/qr-codes` | List Qr |
| POST | `/profiles/{profile_id}/qr-codes` | Create Qr |
| POST | `/profiles/{profile_id}/share-links` | Create Share Link |
| POST | `/public/profiles/{slug}/access-requests` | Request Access |
| PATCH | `/qr-codes/{qr_id}` | Set Qr Status |
| GET | `/qr-codes/{qr_id}/download` | Download Qr |
| POST | `/qr-codes/{qr_id}/replace` | Replace Qr |

## system

| Method | Path | Summary |
|---|---|---|
| GET | `/health` | Health |
