"""Generate docs/API.md (the final-scope REST API) from the live OpenAPI schema: `python -m scripts.api_docs`."""
from collections import defaultdict
from pathlib import Path

from app.main import app

# Operations of the delivered application (administrator console, public profiles, QR codes, signed files).
# Routes of the switched-off features stay in the code but answer 404 and are not listed.
FINAL_SCOPE = {
    "auth": {"POST /auth/login", "POST /auth/refresh", "POST /auth/logout", "POST /auth/logout-all", "GET /auth/me",
             "PATCH /auth/me", "POST /auth/forgot-password", "POST /auth/reset-password", "POST /auth/change-password"},
    "media": {"GET /media/{asset_id}", "GET /media/{asset_id}/url"},
    "public": {"GET /public/profiles/{slug}", "GET /public/profiles/{slug}/meta", "GET /public/qr/{token}",
               "GET /public/qr/{token}/image", "POST /public/profiles/{slug}/events",
               "GET /public/profiles/{slug}/vcard"},
    "system": {"GET /health"},
}
ALL_OF = {"admin-identities", "admin-submissions", "public-submissions"}
TITLES = {"admin-identities": "Administrator: clients, uploads, OCR, QR codes, visiting cards",
          "admin-submissions": "Administrator: customer submissions",
          "public-submissions": "Website form (no sign-in; answers only with a reference number)",
          "auth": "Administrator sign-in and account", "public": "Public profiles and QR codes (no sign-in)",
          "media": "Files (signed links)", "system": "Health"}


def main() -> None:
    spec = app.openapi()
    groups: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for path, ops in spec["paths"].items():
        short = path.removeprefix("/api/v1")
        for method, op in ops.items():
            tag = (op.get("tags") or [short.strip("/").split("/")[0]])[0]
            if tag in ALL_OF or f"{method.upper()} {short}" in FINAL_SCOPE.get(tag, set()):
                groups[tag].append((method.upper(), short, (op.get("summary") or "").replace("|", "/")))
    out = ["# REST API", "",
           "Generated from the OpenAPI schema by `python -m scripts.api_docs`; do not edit by hand.",
           "All paths are under `/api/v1`; the website calls them on its own origin and Next.js forwards them to the "
           "API. Errors are `{\"detail\": ...}` with standard status codes. Administrator endpoints need the "
           "administrator session (email + password sign-in, cookie or bearer token); cookie-authenticated writes need "
           "`X-CSRF-Token` equal to the `sfx_csrf` cookie. Public endpoints need no sign-in and return only published "
           "details. Interactive docs (development only): `http://localhost:8000/api/v1/docs`.", ""]
    total = 0
    for tag in ["admin-identities", "admin-submissions", "public-submissions", "public", "auth", "media", "system"]:
        out += [f"## {TITLES[tag]}", "", "| Method | Path | Summary |", "|---|---|---|"]
        for m, pth, s in sorted(groups[tag], key=lambda x: (x[1], x[0])):
            out.append(f"| {m} | `{pth}` | {s} |")
            total += 1
        out.append("")
    out.insert(3, f"{total} operations.")
    Path(__file__).resolve().parents[2].joinpath("docs/API.md").write_text("\n".join(out), encoding="utf-8",
                                                                          newline="\n")
    print(f"wrote docs/API.md ({total} operations)")


if __name__ == "__main__":
    main()
