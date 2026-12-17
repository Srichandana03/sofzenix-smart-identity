"""Website (marketing) artwork of the card collection: every design carries only Sofzenix branding.

    python -m scripts.card_artwork                  # frontend/public/cards/<code>-front.webp, -back.webp (300 DPI)
    python -m scripts.card_artwork --textures DIR   # 600 DPI PNGs used by references/card-mockups/render_cards.py

Front: the words "Powered by" and the ORIGINAL Sofzenix logo (references/company-branding/sofzenix-logo.webp.png),
in the design's own ink colour. Only the colour is set: the logo's alpha channel (every shape and edge) is copied
exactly, as for the homepage gold logo (scripts/company_branding.py). Nothing is redrawn or resized beyond scaling.
Back: the ORIGINAL Sofzenix company QR code (references/company-branding/sofzenix-company-qr.webp.png). Its module
pattern is read from the supplied image, checked pixel for pixel against it, and handed to the print engine, which
draws exactly those modules with the design's QR colours and a 4-module quiet zone. Every face is then decoded with
zxing-cpp and must give the company address; otherwise nothing is written.

The designs (colours, bands, frames, QR panel) come from the real print engine. These pictures are for the website
only: a client's printed card is built from the client's published details and carries the client's own QR code.
"""
import io
import sys
from pathlib import Path

import numpy as np
import zxingcpp
from PIL import Image

from app.services import pdf as pdfsvc
from app.services import templates as tpl
from app.services.client_designs import DESIGN_CODES, design_spec

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend" / "public" / "cards"
# Homepage hero only: its Luxury Black front shows the existing gold logo file (made by scripts.company_branding,
# #c9a961 = the Signature Black & Gold logo colour) as it is. The collection pictures keep the design's own ink.
GOLD_LOGO = ROOT / "frontend" / "public" / "branding" / "sofzenix-logo-gold.png"
HERO_FACE = ("luxury_black", "luxury_black-front-hero")
BRANDING = ROOT / "references" / "company-branding"
COMPANY_URL = "https://www.sofzenix.com/"
LOGO_W = 36.0  # mm, logo width on the front
LOGO_RATIO = 818 / 1326  # height / width of the original logo
LABEL = "Powered by"
MIN_QR_CONTRAST = 7.0


def official_qr_rows() -> list[str]:
    """The company QR's modules, read from the supplied image and verified against every one of its pixels."""
    im = Image.open(BRANDING / "sofzenix-company-qr.webp.png")
    dark = np.array(im.convert("L")) < 128
    ys, xs = np.where(dark)
    top, left = ys.min(), xs.min()
    run = int(np.argmax(~dark[top, left:]))  # finder pattern: 7 modules wide
    mod = run / 7
    n = round((ys.max() - top + 1) / mod)
    if mod != int(mod) or (ys.max() - top + 1) != n * mod:
        raise SystemExit("company QR: modules are not whole pixels")
    mod = int(mod)
    rows = ["".join("1" if dark[top + r * mod + mod // 2, left + c * mod + mod // 2] else "0" for c in range(n))
            for r in range(n)]
    rebuilt = np.kron(np.array([[ch == "1" for ch in row] for row in rows]), np.ones((mod, mod), bool))
    full = np.zeros_like(dark)
    full[top:top + n * mod, left:left + n * mod] = rebuilt
    if not np.array_equal(full, dark):
        raise SystemExit("company QR: the module pattern does not reproduce the supplied image")
    found = [r.text for r in zxingcpp.read_barcodes(im.convert("L"))]
    if found != [COMPANY_URL]:
        raise SystemExit(f"company QR decodes to {found}, expected {COMPANY_URL}")
    return rows


def logo_png(colour: str) -> bytes:
    """The original logo with only its colour set (alpha copied exactly)."""
    src = np.array(Image.open(BRANDING / "sofzenix-logo.webp.png").convert("RGBA"))
    out = np.empty_like(src)
    out[..., :3] = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    out[..., 3] = src[..., 3]
    buf = io.BytesIO()
    Image.fromarray(out, "RGBA").save(buf, "PNG")
    return buf.getvalue()


def contrast(a: str, b: str) -> float:
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def marketing_layout(code: str, rows: list[str]) -> tuple[dict, bytes]:
    spec = design_spec(code)
    sample = {"display_name": "Name", "title": "Title", "company": "Company"}
    layout = tpl.build_layout(spec, sample, tpl.resolve_settings(spec["defaults"], None, {}), {}, COMPANY_URL)
    front, back = layout["front"], layout["back"]
    texts = [e for e in front["elements"] if e["type"] == "text"]
    name, title, company = texts  # the design's name, designation and company lines (positions and colours)
    centre_y = (name["y"] - name["size"] * 0.25 + company["y"]) / 2  # middle of the design's text block, mm
    logo_h = LOGO_W * LOGO_RATIO
    label_size = 7.4
    top = centre_y - (label_size * 0.26 + 2.6 + logo_h) / 2
    x = name["x"] - (LOGO_W / 2 if name["align"] == "center" else 0)
    divider = {(e["x"], e["y"]) for e in front["elements"] if e["type"] == "rect" and e["h"] <= 0.3 and e["w"] <= 12}
    front["elements"] = [e for e in front["elements"]
                         if e["type"] not in ("text", "image") and (e.get("x"), e.get("y")) not in divider]
    font = title["font"].replace("-bold", "-regular")
    front["elements"] += [
        {"type": "text", "x": name["x"], "y": round(top + label_size * 0.26, 3), "text": LABEL, "font": font,
         "size": label_size, "color": title["color"], "align": name["align"]},
        {"type": "image", "asset_id": "logo", "x": round(x, 3), "y": round(top + label_size * 0.26 + 2.6, 3),
         "w": LOGO_W, "h": round(logo_h, 3), "shape": "rect", "fit": "contain"},
    ]
    qr = next(e for e in back["elements"] if e["type"] == "qr")
    if contrast(qr["dark"], qr["light"]) < MIN_QR_CONTRAST:
        raise SystemExit(f"{code}: QR contrast {contrast(qr['dark'], qr['light']):.1f}:1")
    qr["rows"], qr["quiet"] = rows, 4
    back["elements"] = [e for e in back["elements"] if e["type"] in ("rect", "poly", "qr")]
    return layout, logo_png(name["color"])


def sides(code: str, dpi: int, rows: list[str], logo_file: Path | None = None) -> list[Image.Image]:
    layout, logo = marketing_layout(code, rows)
    if logo_file:
        logo = logo_file.read_bytes()
    pngs = pdfsvc.render_png(pdfsvc.render_card(layout, lambda k: logo if k == "logo" else b"", bleed=False), dpi)
    faces = [Image.open(io.BytesIO(p)).convert("RGB") for p in pngs]
    found = [r.text for r in zxingcpp.read_barcodes(faces[1].convert("L"))]
    if found != [COMPANY_URL]:
        raise SystemExit(f"{code}: back decodes to {found}")
    return faces


def main() -> int:
    textures = Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == "--textures" else None
    out = textures or OUT
    out.mkdir(parents=True, exist_ok=True)
    rows = official_qr_rows()
    for code in DESIGN_CODES:
        for side, im in zip(("front", "back"), sides(code, 600 if textures else 300, rows), strict=True):
            if textures:
                im.save(out / f"{code}-{side}.png")
            else:
                im.save(out / f"{code}-{side}.webp", quality=92, method=6)
    if textures:
        code, name = HERO_FACE
        sides(code, 600, rows, GOLD_LOGO)[0].save(out / f"{name}.png")
    print(f"{len(DESIGN_CODES)} designs -> {out} (company QR {COMPANY_URL} decoded on every back)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
