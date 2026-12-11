"""Homepage company branding: recolour the ORIGINAL Sofzenix logo and company QR code to the website's gold on black.

    python -m scripts.company_branding

Sources (kept unchanged): references/company-branding/sofzenix-logo.webp.png, sofzenix-company-qr.webp.png
Outputs:                  frontend/public/branding/sofzenix-logo-gold.png, sofzenix-company-qr-gold.png

Nothing is redrawn, resized or regenerated:
- Logo: every shape is defined by the alpha channel (no white/grey/dark ink inside), so only RGB is set to the theme
  gold; the alpha channel (shapes, lettering, anti-aliased edges, transparency) is copied exactly.
- QR: each pixel keeps its position; its darkness is remapped (black modules -> gold, white -> the site's black), so
  the module pattern, proportions and quiet zone are the original's. Both files are decoded with zxing-cpp and must
  give the same text, and the thresholded module pattern must be identical; otherwise nothing is written.
"""
import sys
from pathlib import Path

import numpy as np
import zxingcpp
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "references" / "company-branding"
OUT = ROOT / "frontend" / "public" / "branding"
GOLD = (0xC9, 0xA9, 0x61)  # homepage gold (#c9a961)
BLACK = (0x0B, 0x0B, 0x0C)  # homepage background (#0b0b0c)


def decode(im: Image.Image) -> list[str]:
    grey = im.convert("RGB").convert("L")
    found = [r.text for r in zxingcpp.read_barcodes(grey)]
    return found or [r.text for r in zxingcpp.read_barcodes(Image.eval(grey, lambda v: 255 - v))]


def recolour_logo(src: Image.Image) -> Image.Image:
    rgba = np.array(src.convert("RGBA"))
    out = np.empty_like(rgba)
    out[..., :3] = GOLD
    out[..., 3] = rgba[..., 3]
    return Image.fromarray(out, "RGBA")


def recolour_qr(src: Image.Image) -> Image.Image:
    t = np.array(src.convert("RGB").convert("L"), dtype=np.float64)[..., None] / 255.0  # 0 = module, 1 = background
    rgb = np.array(GOLD) * (1 - t) + np.array(BLACK) * t
    return Image.fromarray(np.rint(rgb).astype(np.uint8), "RGB")


def contrast(a, b) -> float:
    def lum(c):
        v = [x / 255 for x in c]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def main() -> int:
    logo_src = Image.open(SRC / "sofzenix-logo.webp.png")
    qr_src = Image.open(SRC / "sofzenix-company-qr.webp.png")
    assert logo_src.format == qr_src.format == "PNG"

    original = decode(qr_src)
    if len(original) != 1:
        print(f"The supplied company QR did not decode to exactly one code: {original}")
        return 1
    qr = recolour_qr(qr_src)
    recoloured = decode(qr)
    pattern_src = np.array(qr_src.convert("L")) < 128
    pattern_new = np.array(qr.convert("L")) > np.mean([sum(GOLD) / 3, sum(BLACK) / 3])  # gold = module
    if recoloured != original or not np.array_equal(pattern_src, pattern_new) or qr.size != qr_src.size:
        print(f"Recoloured QR check FAILED: original {original}, recoloured {recoloured}; nothing written")
        return 1

    logo = recolour_logo(logo_src)
    assert np.array_equal(np.array(logo)[..., 3], np.array(logo_src.convert("RGBA"))[..., 3])

    OUT.mkdir(parents=True, exist_ok=True)
    logo.save(OUT / "sofzenix-logo-gold.png", "PNG", optimize=True, dpi=logo_src.info.get("dpi", (300, 300)))
    qr.save(OUT / "sofzenix-company-qr-gold.png", "PNG", optimize=True)
    print(f"original QR   : {original[0]}")
    print(f"recoloured QR : {recoloured[0]}  (same module pattern, {qr.size[0]}x{qr.size[1]} px, "
          f"contrast {contrast(GOLD, BLACK):.1f}:1)")
    print(f"logo          : {logo.size[0]}x{logo.size[1]} px, alpha identical to the original")
    return 0


if __name__ == "__main__":
    sys.exit(main())
