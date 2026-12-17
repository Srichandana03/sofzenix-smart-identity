"""Declarative card template engine.

Templates are JSON specs (stored as immutable TemplateVersion rows; seeded from template_specs.py).
`build_layout()` resolves a spec against profile data + design settings into a layout: plain JSON in
millimetres (origin top-left of the trim box) with every text line already measured and fitted using
the same embedded TTF fonts the PDF uses. The frontend renders that layout as SVG; pdf.py renders it
to print PDFs. Both renderers consume the identical layout, so preview == print.

Spec element types
  rect     {t, x, y, w, h, fill, r?}
  text     {t, x, y, bind|value|fmt, size, font(regular|bold|italic), color, align?, max_w?, min?, wrap?:[lines, gap],
            upper?, if?, label?}
  image    {t, x, y, w, h, bind(photo|logo), shape(circle|rect|rounded), fit(cover|contain), if?}
  qr       {t, x, y, size}                     -- colours come from the qr_style setting (see QR_STYLES)
  contacts {t, x, y, step, max_w, size, limit, color, label_color}
  brand    {t, x, y, align?, color?, size?}   -- "Powered by Sofzenix" (mandatory in every spec; may be hidden only
                                                 when the platform setting branding.allow_hide permits it)
  stack    {t, cy, x, align?, ax?, max_w, items:[{bind, size, font?, color?, gap?, label?, min?} |
            {image: "logo", w, h, gap?} | {rule: true, w, h, color, gap?}]}
            -- items that have data are centred vertically around cy; a rule is drawn only when text follows it
Text elements and stack items with `bind` are multiplied by the text_scale setting. Elements with
`ax: {left: x, center: x, right: x}` follow the text_align setting.
Colour tokens: $bg $primary $accent $accent_ink (accent at >=4.5:1 on $bg) $text $muted $on_primary $on_accent $on_bg
`if` accepts a data/option key; prefix with "!" to negate.
"""
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.services import qr as qrsvc

CR80_LONG, CR80_SHORT = 85.60, 53.98  # ISO/IEC 7810 ID-1
CARD_THICKNESS_MM = 0.76
CORNER_RADIUS_MM = 3.18
DEFAULT_BLEED, DEFAULT_SAFE = 3.0, 3.0
MIN_DPI = 300
PT_TO_MM = 25.4 / 72
MIN_TEXT_PT = 5.5
LAYOUT_VERSION = 2
BRAND_TEXT = "Powered by Sofzenix"

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT_FAMILIES = {
    "vera": {"label": "Classic Sans (Bitstream Vera)", "regular": "Vera.ttf", "bold": "VeraBd.ttf",
             "italic": "VeraIt.ttf"},
    "poppins": {"label": "Poppins", "regular": "Poppins-Regular.ttf", "bold": "Poppins-SemiBold.ttf",
                "italic": "Poppins-Italic.ttf"},
    "crimson": {"label": "Crimson Text (serif)", "regular": "CrimsonText-Regular.ttf", "bold": "CrimsonText-Bold.ttf",
                "italic": "CrimsonText-Italic.ttf"},
    # Condensed display face (single weight) matching the client's Signature reference card name.
    "fjalla": {"label": "Fjalla One (condensed)", "regular": "FjallaOne-Regular.ttf", "bold": "FjallaOne-Regular.ttf",
               "italic": "FjallaOne-Regular.ttf"},
    # Heavier Poppins cut used only by the ZOZO wordmark of the client's card (matches the reference stroke weight).
    "poppinsbold": {"label": "Poppins Bold", "regular": "Poppins-Bold.ttf", "bold": "Poppins-Bold.ttf",
                    "italic": "Poppins-Bold.ttf"},
    "inter": {"label": "Inter (grotesque sans)", "regular": "Inter-Regular.ttf", "bold": "Inter-Bold.ttf",
              "italic": "Inter-Italic.ttf"},
}
STYLES = ("regular", "bold", "italic")
_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    for fam, files in FONT_FAMILIES.items():
        for style in STYLES:
            pdfmetrics.registerFont(TTFont(f"{fam}-{style}", str(FONT_DIR / files[style])))
    _registered = True


def font_files() -> set[str]:
    return {f[s] for f in FONT_FAMILIES.values() for s in STYLES}


def cap_height(font: str, size_pt: float) -> float:
    """Cap height in mm (from the font's OS/2 table), for optical vertical placement."""
    register_fonts()
    face = pdfmetrics.getFont(font).face
    return (getattr(face, "capHeight", 0) or 700) / 1000 * size_pt * PT_TO_MM


def text_width(text: str, font: str, size_pt: float) -> float:
    register_fonts()
    return pdfmetrics.stringWidth(text, font, size_pt) * PT_TO_MM


def unsupported_chars(text: str, font: str) -> set[str]:
    register_fonts()
    face = pdfmetrics.getFont(font).face
    return {c for c in text if c.strip() and ord(c) not in face.charToGlyph}


HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
QR_DARK_INK = "#111111"


def _lum(h: str) -> float:
    def ch(v):
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink(color: str, bg: str, target: float = 4.5) -> str:
    """Darken (on light backgrounds) or lighten (on dark) a colour until it reaches the target contrast."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    toward = 0 if _lum(bg) > 0.4 else 255
    for step in range(21):
        f = step / 20
        c = "#{:02x}{:02x}{:02x}".format(*tuple(round(v + (toward - v) * f) for v in (r, g, b)))
        if contrast(c, bg) >= target:
            return c
    return on_color(bg)


def on_color(bg: str) -> str:
    return "#ffffff" if contrast(bg, "#ffffff") >= contrast(bg, "#111827") else "#111827"


DEFAULT_SETTINGS = {
    "background_color": "#ffffff", "primary_color": "#111827", "accent_color": "#c6a15b", "text_color": "#111827",
    "font_family": "poppins", "show_photo": True, "show_logo": True, "show_email": True, "show_phone": True,
    "show_whatsapp": False, "show_website": True, "show_location": True, "tagline": "",
    "show_brand": True, "qr_style": "standard", "text_scale": 1.0, "text_align": "",
    # Optional separate family for the cardholder name (stack items with "family": "name"); "" = font_family.
    "name_font": "",
}
# QR colour options. "standard" and "gold_panel" are dark-on-light (what every scanner expects).
# "gold_on_black" inverts the code (light modules on a dark quiet zone): striking, but some scanner apps cannot
# read inverted codes, so the layout carries a warning recommending a dark-on-light option for print.
QR_STYLES = ("standard", "gold_panel", "gold_on_black")
TEXT_ALIGNS = ("left", "center", "right")
QR_MIN_CONTRAST = 7.0
COLOR_KEYS = ("background_color", "primary_color", "accent_color", "text_color")
BOOL_KEYS = tuple(k for k, v in DEFAULT_SETTINGS.items() if isinstance(v, bool))


def resolve_settings(template_defaults: dict | None, brand: dict | None, user: dict | None) -> dict:
    out = dict(DEFAULT_SETTINGS)
    for src in (template_defaults or {}, brand or {}):
        out.update({k: v for k, v in src.items() if k in DEFAULT_SETTINGS and v is not None})
    for k, v in (user or {}).items():
        if k in COLOR_KEYS and isinstance(v, str) and HEX.match(v):
            out[k] = v.lower()
        elif k in BOOL_KEYS and isinstance(v, bool) or k == "font_family" and v in FONT_FAMILIES \
                or k == "name_font" and (v == "" or v in FONT_FAMILIES):
            out[k] = v
        elif k == "tagline" and isinstance(v, str):
            out[k] = v.strip()[:60]
        elif k == "qr_style" and v in QR_STYLES or k == "text_align" and v in ("", *TEXT_ALIGNS):
            out[k] = v
        elif k == "text_scale" and isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = round(min(1.3, max(0.8, float(v))), 2)
    return out


def qr_colors(settings: dict, background: str) -> tuple[str, str, bool]:
    """(module colour, quiet-zone colour, draw a panel behind the code)."""
    style = settings.get("qr_style", "standard")
    if style == "gold_panel":
        return QR_DARK_INK, settings["accent_color"], True
    if style == "gold_on_black":
        return settings["accent_color"], background, False
    return QR_DARK_INK, "#ffffff", True


@dataclass
class Side:
    background: str
    font_family: str
    elements: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    notices: list = field(default_factory=list)  # informational, not a defect (e.g. an intentional inverted QR)

    def font(self, style: str, family: str | None = None) -> str:
        return f"{family or self.font_family}-{style if style in STYLES else 'regular'}"

    def text(self, x, y, text, *, size, color, style="regular", align="left", max_w=None, min_size=MIN_TEXT_PT,
             label="Text", family=None):
        text = (text or "").strip()
        if not text:
            return
        font = self.font(style, family)
        bad = unsupported_chars(text, font)
        if bad:
            self.warnings.append(f"{label}: characters not supported by the card font: {''.join(sorted(bad))}")
        s = size
        if max_w:
            while s > min_size and text_width(text, font, s) > max_w:
                s = round(s - 0.25, 2)
            if text_width(text, font, s) > max_w:
                self.warnings.append(f"{label} was shortened to fit the card")
                while text and text_width(text + "...", font, s) > max_w:
                    text = text[:-1]
                text = text.rstrip() + "..."
        self.elements.append({"type": "text", "x": round(x, 3), "y": round(y, 3), "text": text, "font": font,
                              "size": s, "color": color, "align": align})

    def wrapped(self, x, y, text, *, size, color, max_w, max_lines, gap, style="regular", align="left", label="Text"):
        font = self.font(style)
        words, lines, cur = (text or "").split(), [], ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if not cur or text_width(cand, font, size) <= max_w:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] += " ..."
        for i, line in enumerate(lines):
            self.text(x, y + i * gap, line, size=size, color=color, style=style, align=align, max_w=max_w, label=label)


@dataclass
class Ctx:
    data: dict
    settings: dict
    images: dict  # photo/logo -> {"id","width","height"}
    qr_rows: list[str]
    colors: dict

    def truthy(self, key: str | None) -> bool:
        if not key:
            return True
        neg = key.startswith("!")
        k = key[1:] if neg else key
        if k in ("photo", "logo"):
            v = bool(self.images.get(k)) and self.settings.get(f"show_{k}", True)
        else:
            v = self.data.get(k)
            if v is None:
                v = self.settings.get(k)
            v = bool(v)
        return not v if neg else v

    def color(self, token: str | None) -> str:
        if not token:
            return self.colors["$text"]
        return self.colors.get(token, token if HEX.match(token or "") else self.colors["$text"])

    def contacts(self) -> list[tuple[str, str]]:
        d, s, out = self.data, self.settings, []
        if s["show_phone"] and d.get("phone"):
            out.append(("T", d["phone"]))
        if s["show_whatsapp"] and d.get("whatsapp"):
            out.append(("WA", d["whatsapp"]))
        if s["show_email"] and d.get("email"):
            out.append(("E", d["email"]))
        if s["show_website"] and d.get("website"):
            out.append(("W", re.sub(r"^https?://", "", d["website"]).rstrip("/")))
        if s["show_location"] and d.get("location"):
            out.append(("A", d["location"]))
        return out


def _value(el: dict, ctx: Ctx) -> str:
    if "value" in el:
        v = el["value"]
    elif "fmt" in el:
        try:
            v = el["fmt"].format(**{k: ("" if val is None else val) for k, val in ctx.data.items()})
        except (KeyError, IndexError, ValueError):
            v = ""
    else:
        v = ctx.data.get(el.get("bind", ""))
        if v is None and el.get("bind") == "tagline_or_title":
            v = ctx.data.get("title")
    v = "" if v is None else str(v)
    return v.upper() if el.get("upper") else v


def _render_side(spec: dict, ctx: Ctx, side: Side) -> None:
    for el in spec.get("elements", []):
        if not ctx.truthy(el.get("if")):
            continue
        t = el["t"]
        if t == "rect":
            side.elements.append({"type": "rect", "x": el["x"], "y": el["y"], "w": el["w"], "h": el["h"],
                                  "fill": ctx.color(el["fill"]), "r": el.get("r", 0)})
        elif t == "text":
            x, align = _aligned(el, ctx)
            size = el["size"] * (ctx.settings.get("text_scale", 1.0) if el.get("bind") else 1.0)
            kw = {"size": size, "color": ctx.color(el.get("color")), "style": el.get("font", "regular"),
                  "align": align, "label": el.get("label", el.get("bind", "Text"))}
            if el.get("wrap"):
                side.wrapped(x, el["y"], _value(el, ctx), max_w=el["max_w"], max_lines=el["wrap"][0],
                             gap=el["wrap"][1], **kw)
            else:
                side.text(x, el["y"], _value(el, ctx), max_w=el.get("max_w"), min_size=el.get("min", MIN_TEXT_PT),
                          **kw)
        elif t == "stack":
            _render_stack(el, ctx, side)
        elif t == "image":
            img = ctx.images.get(el["bind"])
            if not img or not ctx.settings.get(f"show_{el['bind']}", True):
                continue
            side.elements.append({"type": "image", "x": el["x"], "y": el["y"], "w": el["w"], "h": el["h"],
                                  "asset_id": img["id"], "fit": el.get("fit", "cover"),
                                  "shape": el.get("shape", "rect"), "src_w": img["width"], "src_h": img["height"]})
            fit = el.get("fit", "cover")
            mm_per_px = (max if fit == "cover" else min)(el["w"] / img["width"], el["h"] / img["height"])
            dpi = 25.4 / mm_per_px
            if dpi < MIN_DPI:
                side.warnings.append(f"{el['bind'].capitalize()} resolution is {dpi:.0f} DPI at print size "
                                     f"(minimum {MIN_DPI}); upload at least {required_px(max(el['w'], el['h']))} px")
        elif t == "qr":
            if "symbol" in el:
                # Size by the visible code (modules only), centred on (cx, cy); the quiet zone is added around it.
                n = len(ctx.qr_rows)
                size = round(el["symbol"] * (n + 2 * qrsvc.QUIET_ZONE_MODULES) / n, 3)
                size = min(size, el.get("max", size))
                el = {**el, "size": size, "x": round(el["cx"] - size / 2, 3), "y": round(el["cy"] - size / 2, 3)}
            dark, light, panel = qr_colors(ctx.settings, side.background)
            if panel:
                side.elements.append({"type": "rect", "x": el["x"] - 0.6, "y": el["y"] - 0.6, "w": el["size"] + 1.2,
                                      "h": el["size"] + 1.2, "fill": light, "r": 1.2})
            side.elements.append({"type": "qr", "x": el["x"], "y": el["y"], "size": el["size"], "rows": ctx.qr_rows,
                                  "dark": dark, "light": light, "quiet": qrsvc.QUIET_ZONE_MODULES})
            mod = qrsvc.module_size_mm(ctx.qr_rows, el["size"])
            if mod < qrsvc.MIN_MODULE_MM:
                side.warnings.append(f"QR module size {mod:.2f} mm is below {qrsvc.MIN_MODULE_MM} mm")
            ratio = contrast(dark, light)
            if ratio < QR_MIN_CONTRAST:
                side.warnings.append(f"QR contrast is {ratio:.1f}:1 (minimum {QR_MIN_CONTRAST:g}:1): choose the "
                                     "standard black-on-white QR or a lighter accent colour")
            if _lum(dark) > _lum(light):
                side.notices.append("Gold-on-black QR is inverted (light modules on dark), as on the reference card. "
                                    "Phone camera apps (iPhone Camera, Google Lens) read it; some older scanner apps "
                                    "cannot. Test-scan a printed proof before ordering.")
        elif t == "contacts":
            for i, (lab, val) in enumerate(ctx.contacts()[:el.get("limit", 4)]):
                yy = el["y"] + i * el["step"]
                side.text(el["x"], yy, lab, size=el["size"], color=ctx.color(el.get("label_color", "$accent")),
                          style="bold")
                side.text(el["x"] + 4.0, yy, val, size=el["size"], color=ctx.color(el.get("color", "$text")),
                          max_w=el["max_w"] - 4.0, label=f"Contact {lab}")
        elif t == "brand":
            if not ctx.settings.get("show_brand", True):
                continue
            size = el.get("size", 4.5)
            color = ctx.color(el.get("color", "$muted"))
            if el.get("mark") == "zozo":
                _zozo_lockup(el, ctx, side, size, color)
            elif el.get("stacked"):
                # Two-line lockup: small "powered by" above a larger "Sofzenix" wordmark; y = wordmark baseline.
                big = el.get("mark_size", size * 1.6)
                side.text(el["x"], el["y"] - el.get("line_gap", 3.8), "powered by", size=size, min_size=size,
                          color=color, style=el.get("lead_style", "regular"), align=el.get("align", "left"),
                          family=el.get("family"))
                side.text(el["x"], el["y"], "Sofzenix", size=big, min_size=big, color=color, style="bold",
                          align=el.get("align", "left"), family=el.get("family"))
            else:
                side.text(el["x"], el["y"], BRAND_TEXT, size=size, min_size=size, color=color,
                          align=el.get("align", "left"), family=el.get("family"))


# "powered by ZOZO" lockup of the client's physical card (use authorised by the client; see SRS "Confirmed client
# card design"). Letter centres are measured from references/pvc-card-back.jpg, in mm relative to the lockup's x
# (the reference's ink starts at 3.2 mm from the card edge); y is the wordmark baseline.
ZOZO_LETTERS = (("Z", 1.10), ("O", 3.615), ("Z", 6.21), ("O", 8.89))
ZOZO_SIZE = 10.0  # pt, Poppins Bold: cap height ~2.48 mm and Z width ~2.1 mm, as on the reference
ZOZO_FONT = "poppinsbold"


def _teardrop(cx: float, cy: float, r: float, tip: float, n: int = 28) -> list[list[float]]:
    """Filled drop pointing left: a circle of radius r centred at (cx, cy) with tangents meeting at (cx - tip, cy)."""
    import math
    a = math.acos(r / tip)  # angle (from the +x axis, mirrored) of the tangent points
    pts = [[round(cx - tip, 3), round(cy, 3)]]
    start, end = math.pi - a, -(math.pi - a)
    for i in range(n + 1):
        t = start + (end - start) * i / n
        pts.append([round(cx + r * math.cos(t), 3), round(cy - r * math.sin(t), 3)])
    return pts


def _zozo_lockup(el: dict, ctx: Ctx, side: Side, lead_size: float, color: str) -> None:
    x, base = el["x"], el["y"]
    family = el.get("family", "poppins")
    side.text(x, base - el.get("line_gap", 3.8), "powered by", size=lead_size, min_size=lead_size, color=color,
              style=el.get("lead_style", "bold"), family=family)
    font = side.font("bold", ZOZO_FONT)
    for ch, dx in ZOZO_LETTERS:
        side.text(x + dx, base, ch, size=ZOZO_SIZE, min_size=ZOZO_SIZE, color=color, style="bold", align="center",
                  family=ZOZO_FONT)
    ox = x + ZOZO_LETTERS[-1][1]  # centre of the last O's counter
    oy = base - cap_height(font, ZOZO_SIZE) / 2
    side.elements.append({"type": "poly", "points": _teardrop(ox + 0.08, oy, 0.45, 0.64), "fill": color})


def _aligned(el: dict, ctx: Ctx) -> tuple[float, str]:
    a = ctx.settings.get("text_align") or ""
    ax = el.get("ax") or {}
    if a in ax:
        return ax[a], a
    return el["x"], el.get("align", "left")


ASCENT, DESCENT = 0.74, 0.24  # of the font size, for vertical centring


def _item_family(it: dict, ctx: Ctx) -> str | None:
    if it.get("family") == "name":
        return ctx.settings.get("name_font") or None
    return it.get("family")


def _render_stack(el: dict, ctx: Ctx, side: Side) -> None:
    """Vertically centre the items that have data around `cy` (true centring for any combination of fields).

    With "metrics": "cap" a text row spans cap top to baseline (optical centring, as measured on printed cards) and
    each item's "gap" is the space from the previous baseline to its cap top; otherwise rows use ASCENT/DESCENT."""
    scale = ctx.settings.get("text_scale", 1.0)
    cap = el.get("metrics") == "cap"
    x, align = _aligned(el, ctx)
    rows = []
    for it in el["items"]:
        if "image" in it:
            img = ctx.images.get(it["image"])
            if img and ctx.settings.get(f"show_{it['image']}", True):
                rows.append(("image", it, it["h"], img))
            continue
        if it.get("rule"):
            rows.append(("rule", it, it["h"], None))
            continue
        val = _value(it, ctx)
        if val.strip():
            size = it["size"] * scale
            fam = _item_family(it, ctx)
            font = side.font(it.get("font", "regular"), fam)
            h = cap_height(font, size) if cap else size * PT_TO_MM * (ASCENT + DESCENT)
            rows.append(("text", {**it, "size": size, "_family": fam, "_font": font}, h, val))
    while rows and rows[-1][0] == "rule":
        rows.pop()
    if not rows:
        return
    total = sum(h for _, _, h, _ in rows) + sum(r[1].get("gap", 0) for r in rows[1:])
    y = el["cy"] - total / 2
    for i, (kind, it, h, payload) in enumerate(rows):
        if i:
            y += it.get("gap", 0)
        if kind == "rule":
            rx = x - it["w"] / 2 if align == "center" else x - it["w"] if align == "right" else x
            side.elements.append({"type": "rect", "x": round(rx, 3), "y": round(y, 3), "w": it["w"], "h": it["h"],
                                  "fill": ctx.color(it["color"]), "r": 0})
        elif kind == "image":
            ix = x - it["w"] / 2 if align == "center" else x - it["w"] if align == "right" else x
            _render_side({"elements": [{"t": "image", "bind": it["image"], "x": round(ix, 3), "y": round(y, 3),
                                        "w": it["w"], "h": it["h"], "fit": "contain"}]}, ctx, side)
        else:
            base = y + (h if cap else it["size"] * PT_TO_MM * ASCENT)
            side.text(x, base, payload, size=it["size"],
                      color=ctx.color(it.get("color")), style=it.get("font", "regular"), align=align,
                      max_w=it.get("max_w", el.get("max_w")), min_size=it.get("min", MIN_TEXT_PT),
                      label=it.get("label", it.get("bind", "Text")), family=it["_family"])
        y += h


def validate_spec(spec: dict) -> list[str]:
    errors = []
    if spec.get("orientation") not in ("landscape", "portrait"):
        errors.append("orientation must be landscape or portrait")
    for side in ("front", "back"):
        els = (spec.get(side) or {}).get("elements")
        if not isinstance(els, list):
            errors.append(f"{side}.elements must be a list")
            continue
        for i, el in enumerate(els):
            if el.get("t") not in ("rect", "text", "image", "qr", "contacts", "brand", "stack"):
                errors.append(f"{side}[{i}]: unknown element type {el.get('t')!r}")
    if not any(el.get("t") == "qr" for s in ("front", "back") for el in (spec.get(s) or {}).get("elements", [])):
        errors.append("template needs a QR element")
    if not any(el.get("t") == "brand" for s in ("front", "back") for el in (spec.get(s) or {}).get("elements", [])):
        errors.append("template needs a branding (brand) element")
    return errors


def dimensions(orientation: str) -> tuple[float, float]:
    return (CR80_LONG, CR80_SHORT) if orientation == "landscape" else (CR80_SHORT, CR80_LONG)


def build_layout(spec: dict, data: dict, settings: dict, images: dict, qr_url: str, *,
                 safe_mm: float = DEFAULT_SAFE, bleed_mm: float = DEFAULT_BLEED) -> dict:
    w, h = dimensions(spec["orientation"])
    s = settings
    colors = {"$bg": s["background_color"], "$primary": s["primary_color"], "$accent": s["accent_color"],
              "$text": s["text_color"], "$muted": "#6b7280" if _lum(s["background_color"]) > 0.4 else "#d1d5db",
              "$on_primary": on_color(s["primary_color"]),
              "$accent_ink": ink(s["accent_color"], s["background_color"]), "$on_accent": on_color(s["accent_color"]),
              "$on_bg": on_color(s["background_color"])}
    ctx = Ctx(data={**data, "tagline": s.get("tagline") or None}, settings=s, images=images,
              qr_rows=qrsvc.matrix_rows(qr_url), colors=colors)
    sides = {}
    warnings: list[str] = []
    notices: list[str] = []
    for name in ("front", "back"):
        side = Side(ctx.color(spec[name].get("background", "$bg")), s["font_family"])
        _render_side(spec[name], ctx, side)
        sides[name] = {"background": side.background, "elements": side.elements}
        warnings += side.warnings
        notices += side.notices
        warnings += _safe_zone_problems(side.elements, name, w, h, safe_mm)
        for el in side.elements:
            if el["type"] == "text":
                bg = _bg_under(side, el)
                if contrast(el["color"], bg) < 3.0:
                    warnings.append(f"{name}: low contrast text '{el['text'][:20]}' (ratio {contrast(el['color'], bg):.1f})")
    return {"version": LAYOUT_VERSION, "orientation": spec["orientation"], "width_mm": w, "height_mm": h,
            "bleed_mm": bleed_mm, "safe_mm": safe_mm, "corner_radius_mm": CORNER_RADIUS_MM,
            "thickness_mm": CARD_THICKNESS_MM, "qr_url": qr_url, "settings": s,
            "front": sides["front"], "back": sides["back"], "warnings": list(dict.fromkeys(warnings)),
            "notices": list(dict.fromkeys(notices))}


def _bg_under(side: Side, el: dict) -> str:
    """Colour of the topmost rect under a text element's anchor point."""
    bg = side.background
    for r in side.elements:
        if r["type"] == "rect" and r["x"] <= el["x"] <= r["x"] + r["w"] and r["y"] <= el["y"] - 0.5 <= r["y"] + r["h"]:
            bg = r["fill"]
    return bg


def _safe_zone_problems(elements: list, name: str, w: float, h: float, safe: float) -> list[str]:
    out = []
    for el in elements:
        if el["type"] == "rect":
            continue
        if el["type"] == "poly":
            xs, ys = [p[0] for p in el["points"]], [p[1] for p in el["points"]]
            box = (min(xs), min(ys), max(xs), max(ys))
        elif el["type"] == "text":
            tw = text_width(el["text"], el["font"], el["size"])
            x0 = el["x"] - (tw / 2 if el["align"] == "center" else tw if el["align"] == "right" else 0)
            box = (x0, el["y"] - el["size"] * PT_TO_MM * 0.75, x0 + tw, el["y"] + el["size"] * PT_TO_MM * 0.22)
        else:
            sz = el.get("size")
            box = (el["x"], el["y"], el["x"] + (sz or el["w"]), el["y"] + (sz or el["h"]))
        if box[0] < safe - 0.01 or box[1] < safe - 0.01 or box[2] > w - safe + 0.01 or box[3] > h - safe + 0.01:
            label = el.get("text", el["type"])[:24]
            out.append(f"{name}: '{label}' is outside the {safe:g} mm safe zone")
    return out


def required_px(mm: float) -> int:
    return math.ceil(mm / 25.4 * MIN_DPI)
