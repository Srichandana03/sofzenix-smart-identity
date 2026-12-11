"""A4 documents: GST invoice and structured resume PDF (ReportLab platypus, embedded fonts)."""
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.services.templates import register_fonts

MIDNIGHT, GOLD, SLATE = colors.HexColor("#111827"), colors.HexColor("#8a6d2f"), colors.HexColor("#64748b")


def _styles():
    register_fonts()
    base = ParagraphStyle("b", fontName="poppins-regular", fontSize=9.5, leading=13.5, textColor=MIDNIGHT)
    return {
        "base": base,
        "small": ParagraphStyle("s", parent=base, fontSize=8, leading=11, textColor=SLATE),
        "h1": ParagraphStyle("h1", parent=base, fontName="poppins-bold", fontSize=20, leading=24),
        "h2": ParagraphStyle("h2", parent=base, fontName="poppins-bold", fontSize=11, leading=15, textColor=GOLD,
                             spaceBefore=8, spaceAfter=2),
        "bold": ParagraphStyle("bd", parent=base, fontName="poppins-bold"),
    }


def _p(text, style) -> Paragraph:
    return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)


def _rs(paise: int) -> str:
    return f"Rs {paise / 100:,.2f}"


def invoice_pdf(db: Session, order, invoice) -> bytes:
    from app.services.pricing import DEFAULT_COMMERCE, get_setting
    st = _styles()
    c = get_setting(db, "commerce", DEFAULT_COMMERCE)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Invoice {invoice.invoice_number}", author="Sofzenix")
    sh = order.shipping
    story = [_p("TAX INVOICE", st["h1"]), _p(c["seller_name"] + (f" | GSTIN {c['seller_gstin']}" if c["seller_gstin"]
                                                               else " | GSTIN: not configured"), st["small"]),
             _p(c["seller_address"], st["small"]), Spacer(1, 6 * mm),
             Table([[_p(f"Invoice: {invoice.invoice_number}<br/>Order: {order.order_number}<br/>"
                        f"Date: {invoice.issued_at:%d %b %Y}", st["base"]),
                     _p(f"Bill/Ship to:\n{sh['recipient']}\n{sh['line1']}\n{sh.get('line2') or ''}\n"
                        f"{sh['city']}, {sh['state']} {sh['postal_code']}\n{sh['phone']}", st["base"])]],
                   colWidths=[85 * mm, 89 * mm]), Spacer(1, 6 * mm)]
    rows = [["Item", "Finish", "Qty", "Unit", "Amount"]]
    for it in order.items:
        rows.append([f"PVC card - {it.design_snapshot.get('template', 'design')}", it.finish, str(it.quantity),
                     _rs(it.list_price_paise), _rs(it.list_price_paise * it.quantity)])
    rows += [["", "", "", "Subtotal", _rs(order.subtotal_paise)],
             ["", "", "", "Bulk discount", "- " + _rs(order.discount_paise)],
             ["", "", "", "Shipping", _rs(order.shipping_paise)],
             ["", "", "", f"GST {c['gst_percent']}%", _rs(order.tax_paise)],
             ["", "", "", "Total", _rs(order.total_paise)]]
    t = Table(rows, colWidths=[70 * mm, 24 * mm, 14 * mm, 32 * mm, 34 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "poppins-regular", 9),
                           ("FONT", (0, 0), (-1, 0), "poppins-bold", 9), ("FONT", (3, -1), (-1, -1), "poppins-bold", 10),
                           ("LINEBELOW", (0, 0), (-1, 0), 0.6, MIDNIGHT), ("LINEABOVE", (3, -1), (-1, -1), 0.6, MIDNIGHT),
                           ("ALIGN", (2, 0), (-1, -1), "RIGHT")]))
    story += [t, Spacer(1, 8 * mm),
              _p("GST split (CGST/SGST vs IGST) depends on the seller's registered state and must be configured "
                 "before issuing invoices for real transactions.", st["small"])]
    if any(p.is_simulated for p in order.payments):
        story.append(_p("SIMULATED PAYMENT - development environment - not a valid tax invoice.", st["h2"]))
    doc.build(story)
    return buf.getvalue()


def resume_pdf(content: dict) -> bytes:
    """Structured resume from privacy-filtered content."""
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Resume - {content['display_name']}", author="Sofzenix")
    r, sec = content.get("resume") or {}, content.get("sections") or {}
    contact = " | ".join(x for x in (content.get("email"), content.get("phone"), content.get("location"),
                                     r.get("portfolio_url")) if x)
    story = [_p(content["display_name"], st["h1"]), _p(content.get("title"), st["bold"]), _p(contact, st["small"]),
             HRFlowable(width="100%", color=GOLD, thickness=0.8, spaceBefore=4, spaceAfter=4)]

    def section(title, items):
        if items:
            story.append(_p(title, st["h2"]))
            story.extend(items)

    section("Objective", [_p(r.get("objective"), st["base"])] if r.get("objective") else [])
    section("Summary", [_p(r.get("summary") or content.get("about"), st["base"])]
            if (r.get("summary") or content.get("about")) else [])
    section("Experience", [x for e in sec.get("experience", []) for x in (
        _p(f"{e['role']} - {e['company']}", st["bold"]),
        _p(f"{e.get('start_date') or ''} - {'Present' if e.get('is_current') else e.get('end_date') or ''}", st["small"]),
        _p(e.get("responsibilities"), st["base"]))])
    section("Education", [x for e in sec.get("education", []) for x in (
        _p(", ".join(v for v in (e.get("degree"), e.get("specialization")) if v) or e["institution"], st["bold"]),
        _p(f"{e['institution']} {e.get('start_date') or ''}-{e.get('end_date') or ''} {e.get('grade') or ''}",
           st["small"]))])
    skills = sec.get("skills", [])
    section("Skills", [_p(", ".join(s["name"] + (f" ({s['proficiency']})" if s.get("proficiency") else "")
                                    for s in skills), st["base"])] if skills else [])
    section("Projects", [x for pr in sec.get("projects", []) for x in (
        _p(pr["title"] + (f" - {pr['link']}" if pr.get("link") else ""), st["bold"]),
        _p(pr.get("description"), st["base"]),
        _p(", ".join(pr.get("technologies") or []), st["small"]))])
    section("Certifications", [_p(f"{c['name']} - {c.get('issuer') or ''} {c.get('issue_date') or ''}", st["base"])
                               for c in sec.get("certifications", [])])
    section("Achievements", [_p(f"{a['title']}: {a.get('description') or ''}", st["base"])
                             for a in sec.get("achievements", [])])
    langs = sec.get("languages", [])
    section("Languages", [_p(", ".join(lg["name"] for lg in langs), st["base"])] if langs else [])
    story += [Spacer(1, 6 * mm), _p("Generated by Sofzenix Smart Digital Identity", st["small"])]
    doc.build(story)
    return buf.getvalue()
