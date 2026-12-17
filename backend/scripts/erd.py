"""Generate docs/ERD.md (Mermaid erDiagram) from the SQLAlchemy models. Usage: python -m scripts.erd"""
from pathlib import Path

from app.models import Base

GROUPS = {
    "Identity & access": ["users", "roles", "user_roles", "auth_sessions", "verification_tokens", "consents"],
    "Companies": ["companies", "departments", "company_members", "company_invitations", "bulk_import_jobs"],
    "Profiles": ["profiles", "visiting_card_details", "customer_submissions",
                 "resume_details", "education", "work_experience", "skills",
                 "projects", "certifications", "achievements", "languages", "social_links", "business_services",
                 "gallery_items", "profile_versions", "profile_reviews", "profile_privacy", "profile_access_grants",
                 "profile_access_requests", "profile_events", "media_assets"],
    "QR & cards": ["qr_codes", "qr_scan_logs", "card_templates", "template_versions", "card_designs"],
    "Commerce & operations": ["products", "addresses", "orders", "order_items", "payments", "refunds", "invoices",
                              "order_status_history", "webhook_events", "print_jobs", "shipments"],
    "System": ["settings", "notifications", "audit_logs", "email_outbox", "stored_files"],
}


def col_type(c) -> str:
    t = type(c.type).__name__.lower()
    return {"uuid": "uuid", "string": "string", "text": "text", "integer": "int", "boolean": "bool",
            "datetime": "timestamptz", "date": "date", "json": "json", "variant": "json"}.get(t, t)


def diagram(tables) -> str:
    lines = ["erDiagram"]
    names = {t.name for t in tables}
    for t in tables:
        lines.append(f"    {t.name} {{")
        for c in t.columns:
            keys = []
            if c.primary_key:
                keys.append("PK")
            if c.foreign_keys:
                keys.append("FK")
            if c.unique:
                keys.append("UK")
            lines.append(f"        {col_type(c)} {c.name}{' ' + ','.join(keys) if keys else ''}")
        lines.append("    }")
    rels = []
    for t in tables:
        for fk in t.foreign_keys:
            ref = fk.column.table.name
            if ref in names and ref != t.name:
                card = "||--o|" if fk.parent.unique else "||--o{"
                rels.append(f"    {ref} {card} {t.name} : {fk.parent.name}")
    return "\n".join(lines + sorted(set(rels)))


def main() -> None:
    meta = Base.metadata.tables
    grouped = {n for g in GROUPS.values() for n in g}
    missing = sorted(set(meta) - grouped)
    out = ["# Entity-relationship diagram", "",
           f"Generated from the SQLAlchemy models by `python -m scripts.erd` ({len(meta)} tables). "
           "Do not edit by hand.", "",
           "Conventions: UUID primary keys, money in integer paise, enum-like columns are strings validated by "
           "Python StrEnums, timestamps are timezone-aware.", ""]
    for title, names in GROUPS.items():
        tables = [meta[n] for n in names if n in meta]
        # include referenced tables from other groups as context-free stubs only via relationships
        out += [f"## {title}", "", "```mermaid", diagram(tables), "```", ""]
    if missing:
        out += ["## Other", "", "```mermaid", diagram([meta[n] for n in missing]), "```", ""]
    out += ["## Cross-group relationships", "", "| Table | Column | References |", "|---|---|---|"]
    gid = {n: g for g, ns in GROUPS.items() for n in ns}
    for t in meta.values():
        for fk in t.foreign_keys:
            ref = fk.column.table.name
            if gid.get(ref) != gid.get(t.name):
                out.append(f"| {t.name} | {fk.parent.name} | {ref}.{fk.column.name} |")
    Path(__file__).resolve().parents[2].joinpath("docs", "ERD.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote docs/ERD.md ({len(meta)} tables, ungrouped: {missing})")


if __name__ == "__main__":
    main()
