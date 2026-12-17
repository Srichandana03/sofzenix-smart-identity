"""Profile content snapshots and privacy filtering.

`build_content()` serialises a profile (core fields + detail tables + ordered sections) into the JSON stored
in ProfileVersion.content. `filter_content()` applies field-level privacy rules for a viewer level and is used
for every output: public pages, VCF, resume PDF, printed cards. Rules are read live, so restrictive changes
apply immediately to every published version and export (FR-05).
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SECTION_MODELS, Company, FieldRule, Profile

SECTION_FIELDS = {
    "education": ("institution", "degree", "specialization", "start_date", "end_date", "grade"),
    "experience": ("company", "role", "start_date", "end_date", "is_current", "responsibilities"),
    "skills": ("name", "category", "proficiency"),
    "projects": ("title", "description", "technologies", "link"),
    "certifications": ("name", "issuer", "issue_date", "expiry_date", "credential_id", "credential_url"),
    "achievements": ("title", "description", "date"),
    "languages": ("name", "proficiency"),
    "social_links": ("platform", "url"),
    "services": ("kind", "name", "description"),
    "gallery": ("asset_id", "caption"),
}
VISITING_FIELDS = ("business_name", "business_logo_asset_id", "business_description", "industry", "whatsapp",
                   "website", "address", "maps_url", "hours", "brochure_asset_id")
RESUME_FIELDS = ("objective", "summary", "experience_years", "current_company", "resume_asset_id", "availability",
                 "portfolio_url", "whatsapp")
CORE_FIELDS = ("display_name", "title", "email", "phone", "location", "about", "additional_info")

# privacy group -> paths it controls
GROUPS = {
    "email": [("core", "email")], "phone": [("core", "phone")],
    "whatsapp": [("visiting", "whatsapp"), ("resume", "whatsapp")],
    "location": [("core", "location"), ("visiting", "address"), ("visiting", "maps_url")],
    "photo": [("core", "photo_asset_id"), ("core", "cover_asset_id")],
    "about": [("core", "about"), ("core", "additional_info"), ("resume", "objective"), ("resume", "summary"),
              ("visiting", "business_description")],
    "attachments": [("resume", "resume_asset_id"), ("sections", "gallery"), ("visiting", "brochure_asset_id")],
    "social_links": [("sections", "social_links"), ("resume", "portfolio_url")],
    "hours": [("visiting", "hours")],
    "gallery": [("sections", "gallery")],
    **{g: [("sections", g)] for g in ("education", "experience", "skills", "projects", "certifications",
                                       "achievements", "languages", "services")},
}
LEVELS = {"public": 0, "authorized": 1, "manager": 2}
RULE_MIN_LEVEL = {FieldRule.PUBLIC: 0, FieldRule.PRIVATE: 1, FieldRule.HIDDEN: 2}


def _s(v):
    return str(v) if v is not None and not isinstance(v, (str, int, bool, list, dict, float)) else v


def build_content(db: Session, p: Profile) -> dict:
    content = {f: getattr(p, f) for f in CORE_FIELDS}
    content.update(type=p.type, slug=p.slug, photo_asset_id=_s(p.photo_asset_id),
                   company_id=_s(p.company_id), theme=p.theme or "classic", cover_asset_id=_s(p.cover_asset_id))
    content["visiting"] = {f: _s(getattr(p.visiting, f)) for f in VISITING_FIELDS} if p.visiting else None
    if p.visiting and p.visiting.card_design:  # only when chosen: earlier versions (Black & Gold) stay identical
        content["visiting"]["card_design"] = p.visiting.card_design
    content["resume"] = {f: _s(getattr(p.resume, f)) for f in RESUME_FIELDS} if p.resume else None
    sections = {}
    for name, model in SECTION_MODELS.items():
        rows = db.scalars(select(model).where(model.profile_id == p.id).order_by(model.display_order, model.id)).all()
        sections[name] = [{"id": str(r.id), **{f: _s(getattr(r, f)) for f in SECTION_FIELDS[name]}} for r in rows]
    content["sections"] = sections
    if p.company_id:
        co = db.get(Company, p.company_id)
        content["company"] = {"name": co.name, "logo_asset_id": _s(co.logo_asset_id), "website": co.website,
                              "brand_primary": co.brand_primary, "brand_accent": co.brand_accent} if co else None
    else:
        content["company"] = None
    return content


def filter_content(content: dict, rules: dict[str, str], level: str) -> dict:
    lvl = LEVELS[level]
    out = {**content, "visiting": dict(content["visiting"]) if content.get("visiting") else None,
           "resume": dict(content["resume"]) if content.get("resume") else None,
           "sections": dict(content.get("sections") or {})}
    if out["visiting"]:
        out["visiting"].pop("card_design", None)  # print setting for the administrator, not part of the profile
    for group, paths in GROUPS.items():
        if lvl >= RULE_MIN_LEVEL.get(rules.get(group, FieldRule.PUBLIC), 0):
            continue
        for area, key in paths:
            if area == "core":
                out[key] = None
            elif area == "sections":
                out["sections"][key] = []
            elif out.get(area):
                out[area][key] = [] if key == "hours" else None
    return out


def contact_methods(content: dict) -> int:
    v = content.get("visiting") or {}
    r = content.get("resume") or {}
    return sum(1 for x in (content.get("email"), content.get("phone"), v.get("whatsapp"), r.get("whatsapp")) if x)


def card_data(content: dict, display_url: str) -> dict:
    """Flatten privacy-filtered content into the keys card templates bind to."""
    v, r, sec = content.get("visiting") or {}, content.get("resume") or {}, content.get("sections") or {}
    company = (v.get("business_name") or (content.get("company") or {}).get("name") or r.get("current_company"))
    edu = []
    for e in sec.get("education", [])[:2]:
        line = ", ".join(x for x in (e.get("degree"), e.get("institution")) if x)
        if e.get("end_date"):
            line += f" ({e['end_date'][:4]})"
        edu.append(line)
    exp = (sec.get("experience") or [{}])[0] if sec.get("experience") else {}
    years = r.get("experience_years")
    website = v.get("website") or r.get("portfolio_url")
    return {
        "display_name": content.get("display_name"), "title": content.get("title"), "company": company,
        "email": content.get("email"), "phone": content.get("phone"),
        "whatsapp": v.get("whatsapp") or r.get("whatsapp"), "website": website,
        "location": content.get("location"),
        "skills": "  ·  ".join(s["name"] for s in sec.get("skills", [])[:8]) or None,
        "experience_years": years, "years_label": f"{years}+ years experience" if years else None,
        "open_to_work": r.get("availability") == "open_to_work",
        "edu1": edu[0] if edu else None, "edu2": edu[1] if len(edu) > 1 else None,
        "latest_role": exp.get("role"), "latest_org": exp.get("company"), "url": display_url,
    }


def vcard(content: dict, page_url: str) -> str:
    def e(v: str) -> str:
        # RFC 6350 escaping; CR/CRLF too, so no value can start a new vCard property line.
        v = re.sub(r"([\\,;])", r"\\\1", str(v))
        return re.sub(r"\r\n|\r|\n", r"\\n", re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", v))
    v = content.get("visiting") or {}
    r = content.get("resume") or {}
    name = content["display_name"]
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{e(name)}", f"N:{e(name)};;;;"]
    org = v.get("business_name") or (content.get("company") or {}).get("name") or r.get("current_company")
    if org:
        lines.append(f"ORG:{e(org)}")
    if content.get("title"):
        lines.append(f"TITLE:{e(content['title'])}")
    if content.get("phone"):
        lines.append(f"TEL;TYPE=CELL:{e(content['phone'])}")
    if v.get("whatsapp") or r.get("whatsapp"):
        lines.append(f"TEL;TYPE=WHATSAPP:{e(v.get('whatsapp') or r.get('whatsapp'))}")
    if content.get("email"):
        lines.append(f"EMAIL;TYPE=INTERNET:{e(content['email'])}")
    if v.get("website"):
        lines.append(f"URL:{e(v['website'])}")
    if v.get("address"):
        lines.append(f"ADR;TYPE=WORK:;;{e(v['address'])};;;;")
    for s in (content.get("sections") or {}).get("social_links", []):
        lines.append(f"X-SOCIALPROFILE;TYPE={e(s['platform'])}:{e(s['url'])}")
    lines += [f"NOTE:{e(page_url)}", "END:VCARD"]
    return "\r\n".join(lines) + "\r\n"
