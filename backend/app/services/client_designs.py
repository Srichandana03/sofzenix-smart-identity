"""Card designs a client can choose for the physical visiting card (premium website, SRS F-19).

Every design is a real print template for `templates.build_layout` + `pdf.render_card`: CR80 85.60 x 53.98 mm, 300 DPI,
name / designation / company on the front, the client's own QR code centred on the back with the "powered by Sofzenix"
lockup bottom-left (same back geometry as the approved card, so the QR size and quiet zone are identical).

- `black_gold` is the approved card every existing client has (`template_specs.CLIENT_CARD_SPEC`, unchanged). It is the
  default and is stored as NULL in `visiting_card_details.card_design`, so existing records need no change.
- The others are stored as `card_templates` rows of type "client" (hidden from the commercial template gallery) with
  immutable `template_versions`, by `app.main.sync_templates`.
- `custom_*` are the customised-card colourways: one layout, curated colour pairs. The colours are fixed here rather
  than free-form so that text contrast (>= 4.5:1) and QR contrast (>= 7:1) are guaranteed and tested for each one.

Colours are flat print colours: "silver" and "gold" name a colour, not a metal or a foil. The frontend catalogue
(frontend/src/lib/card-designs.ts) lists the same codes; tests/test_client_designs.py keeps the two in step.
"""
from app.services.template_specs import CLIENT_CARD_SPEC, SIG_QR_SYMBOL, H, W

DEFAULT_DESIGN = "black_gold"
DESIGN_TYPE = "client"


def _text(bind: str, size: float, color: str, *, gap: float = 0, font: str = "bold", family: str | None = None,
          label: str = "", low: float = 5.0) -> dict:
    item = {"bind": bind, "size": size, "font": font, "color": color, "gap": gap, "label": label, "min": low}
    return {**item, "family": family} if family else item


def _design(*, name: str, description: str, sort: int, bg: str, ink: str, soft: str, rule: str, name_family: str,
            name_size: float, qr_light: str, brand: str, align: str = "center", cy: float = 26.6,
            extra: tuple = (), font: str = "inter") -> dict:
    """`ink` name colour, `soft` designation/company colour, `rule` the hairline between them, `qr_light` the QR's
    light modules and quiet zone (modules are always near-black: dark on light, readable by every scanner)."""
    left = align == "left"
    stack = {"t": "stack", "cy": cy, "x": 9.0 if left else W / 2, "align": align, "max_w": 72.0 if left else 77.0,
             "metrics": "cap", "items": [
                 _text("display_name", name_size, ink, family=name_family, label="Name", low=7.0),
                 {"rule": True, "w": 11.0, "h": 0.3, "color": rule, "gap": 3.3},
                 _text("title", 7.6, soft, gap=3.3, font="regular", label="Designation"),
                 _text("company", 8.6, ink, gap=1.9, label="Company"),
             ]}
    defaults = {"background_color": bg, "primary_color": ink, "accent_color": qr_light, "text_color": ink,
                "font_family": font, "qr_style": "gold_panel", "show_logo": False, "show_photo": False}
    return {"name": name, "type": DESIGN_TYPE, "orientation": "landscape", "sort": sort, "description": description,
            "spec": {"orientation": "landscape", "defaults": defaults, "locked": True,
                     "front": {"background": "$bg", "elements": [*extra, stack]},
                     "back": {"background": "$bg", "elements": [
                         {"t": "qr", "cx": W / 2, "cy": H / 2, "symbol": SIG_QR_SYMBOL, "max": H - 8.0},
                         {"t": "brand", "stacked": True, "x": 3.2, "y": 50.1, "color": brand, "size": 6.1,
                          "mark_size": 9.9, "line_gap": 3.8, "family": "poppins", "lead_style": "bold"}]}}}


def _frame(color: str, inset: float = 4.0, t: float = 0.25) -> tuple:
    """A hairline frame inside the 3 mm safe margin, so a small cutting shift never clips it."""
    w, h = W - 2 * inset, H - 2 * inset
    return ({"t": "rect", "x": inset, "y": inset, "w": w, "h": t, "fill": color},
            {"t": "rect", "x": inset, "y": H - inset - t, "w": w, "h": t, "fill": color},
            {"t": "rect", "x": inset, "y": inset, "w": t, "h": h, "fill": color},
            {"t": "rect", "x": W - inset - t, "y": inset, "w": t, "h": h, "fill": color})


def _custom(sort: int, label: str, bg: str, ink: str, soft: str, rule: str, qr_light: str) -> dict:
    return _design(name=f"Customized - {label}", sort=sort, description=f"Customized card in {label.lower()}.",
                   bg=bg, ink=ink, soft=soft, rule=rule, qr_light=qr_light, brand=ink, align="left",
                   name_family="poppins", name_size=15.5, font="poppins",
                   extra=({"t": "rect", "x": 0, "y": 0, "w": 3.0, "h": H, "fill": rule},))


CLIENT_DESIGNS: dict[str, dict] = {
    "luxury_black": _design(
        name="Luxury Black", sort=210, description="Deep black with ivory serif lettering and a fine bronze line.",
        bg="#0a0908", ink="#efe7da", soft="#c9a27c", rule="#a87449", name_family="crimson", name_size=19.0,
        qr_light="#efe7da", brand="#efe7da", align="left"),
    "sleek_silver": _design(
        name="Sleek Silver", sort=220, description="Cool silver-grey with crisp charcoal lettering.",
        bg="#c5c8cc", ink="#17191c", soft="#33373c", rule="#17191c", name_family="inter", name_size=15.5,
        qr_light="#c5c8cc", brand="#17191c", align="left"),
    "aura_white": _design(
        name="Aura White", sort=230, description="Warm white with espresso serif lettering and generous space.",
        bg="#faf8f4", ink="#28150c", soft="#6b4a33", rule="#a9794f", name_family="crimson", name_size=19.0,
        qr_light="#faf8f4", brand="#28150c"),
    "royal_gold": _design(
        name="Royal Gold", sort=240, description="Rich gold tone with deep espresso lettering in a fine frame.",
        bg="#cda751", ink="#1d0f07", soft="#341d0f", rule="#1d0f07", name_family="crimson", name_size=19.0,
        qr_light="#cda751", brand="#1d0f07", extra=_frame("#5c3b17"), cy=26.99),
    "custom_espresso": _custom(310, "Espresso", "#28150c", "#f0e6d8", "#d3b08c", "#b07a4c", "#f0e6d8"),
    "custom_navy": _custom(320, "Midnight Navy", "#101b30", "#eef1f6", "#b9c4d8", "#8ea0c0", "#eef1f6"),
    "custom_forest": _custom(330, "Forest Green", "#12291f", "#f0ede0", "#c9bd94", "#b59b5b", "#f0ede0"),
    "custom_burgundy": _custom(340, "Burgundy", "#3d0f18", "#f5e9e2", "#e0b8a6", "#c98f78", "#f5e9e2"),
}
DESIGN_CODES = (DEFAULT_DESIGN, *CLIENT_DESIGNS)


def normalise(code: str | None) -> str | None:
    """Stored value of a design code: the default is NULL. Raises ValueError for an unknown code."""
    if code in (None, "", DEFAULT_DESIGN):
        return None
    if code not in CLIENT_DESIGNS:
        raise ValueError("Unknown card design")
    return code


def design_name(code: str | None) -> str:
    return CLIENT_DESIGNS[code]["name"] if code in CLIENT_DESIGNS else "Signature Black & Gold"


def design_spec(code: str | None) -> dict:
    return CLIENT_DESIGNS[code]["spec"] if code in CLIENT_DESIGNS else CLIENT_CARD_SPEC
