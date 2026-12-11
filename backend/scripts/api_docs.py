"""Generate docs/API.md from the live OpenAPI schema: `python -m scripts.api_docs`."""
from collections import defaultdict
from pathlib import Path

from app.main import app

SRS_MAP = [
    ("POST /profiles/{id}/qr, GET /profiles/{id}/qr", "POST/GET /profiles/{profile_id}/qr-codes"),
    ("GET /qr/{id}/download", "GET /qr-codes/{qr_id}/download?fmt=png|svg"),
    ("PATCH /qr/{id}/status", "PATCH /qr-codes/{qr_id} {status}"),
    ("POST /qr/{id}/replace", "POST /qr-codes/{qr_id}/replace"),
    ("public GET /q/{token}", "Next.js page /q/{token} -> GET /public/qr/{token} (logs a scan)"),
    ("GET/PATCH /companies/{id}", "GET/PATCH /company (the caller's own company)"),
    ("POST /invitations/accept", "POST /company/invitations/accept"),
    ("GET /imports/{id}", "GET /company/imports/{job_id}"),
    ("POST/GET /profiles/{id}/access-grants",
     "GET /profiles/{profile_id}/grants (created by approving a request or a share link)"),
    ("PATCH /access-requests/{id}", "POST /access-requests/{request_id}/decision"),
    ("DELETE /access-grants/{id}", "DELETE /grants/{grant_id}"),
    ("POST /profiles/{id}/share-link", "POST /profiles/{profile_id}/share-links"),
    ("CRUD profile services/education/...", "/profiles/{profile_id}/sections/{name}[/{item_id}] (+ /reorder)"),
    ("GET /templates/{id}", "GET /templates (full specs) and /templates/{template_id}/sample"),
    ("POST /card-designs, GET/PATCH /card-designs/{id}", "POST /designs, GET/PATCH /designs/{design_id}"),
    ("POST /card-designs/{id}/preview", "GET /designs/{design_id}/layout and /proof (PDF)"),
    ("POST /orders/{id}/payment", "POST /payments/create-order {order_id}"),
    ("POST /orders/{id}/reprint",
     "POST /orders/{order_id}/reprint-request (customer), POST /admin/orders/{order_id}/reprint (admin)"),
    ("POST /webhooks/razorpay", "POST /payments/webhook"),
]


def main() -> None:
    spec = app.openapi()
    groups: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for path, ops in spec["paths"].items():
        short = path.removeprefix("/api/v1")
        for method, op in ops.items():
            tag = (op.get("tags") or [short.strip("/").split("/")[0]])[0]
            summary = (op.get("summary") or "").replace("|", "/")
            groups[tag].append((method.upper(), short, summary))
    out = ["# REST API", "",
           "Generated from the OpenAPI schema by `python -m scripts.api_docs`; do not edit by hand.",
           "Interactive docs (development only): `http://localhost:8000/api/v1/docs`, schema at `/api/v1/openapi.json`.", "",
           "All paths are under `/api/v1`. Errors are `{\"detail\": ...}` with standard status codes (404 for "
           "resources that exist but belong to someone else). Cookie-authenticated writes need `X-CSRF-Token` "
           "equal to the `sfx_csrf` cookie; bearer tokens are also accepted. Admin endpoints need the "
           "administrator session (password sign-in; the /auth/mfa/* routes exist only with COMMERCE_ENABLED=true).", "",
           "## SRS path mapping", "", "| SRS baseline | Implemented as |", "|---|---|"]
    out += [f"| `{a}` | `{b}` |" for a, b in SRS_MAP]
    total = 0
    for tag in sorted(groups):
        out += ["", f"## {tag}", "", "| Method | Path | Summary |", "|---|---|---|"]
        for m, pth, s in sorted(groups[tag], key=lambda x: (x[1], x[0])):
            out.append(f"| {m} | `{pth}` | {s} |")
            total += 1
    out.insert(3, f"{total} operations.")
    Path(__file__).resolve().parents[2].joinpath("docs/API.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote docs/API.md ({total} operations)")


if __name__ == "__main__":
    main()
