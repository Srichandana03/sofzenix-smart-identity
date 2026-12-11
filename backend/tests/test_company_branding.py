"""Homepage company branding (references/company-branding -> frontend/public/branding, scripts/company_branding.py):
the recoloured files must be the ORIGINAL logo and company QR, only recoloured."""
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.company_branding import BLACK, GOLD, contrast, decode

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "references" / "company-branding"
OUT = ROOT / "frontend" / "public" / "branding"


def test_company_qr_recoloured_without_changing_destination_or_pattern():
    original = Image.open(SRC / "sofzenix-company-qr.webp.png")
    gold = Image.open(OUT / "sofzenix-company-qr-gold.png")
    assert gold.format == "PNG" and gold.size == original.size == (330, 330)  # not resized or cropped
    assert decode(original) == decode(gold) == ["https://www.sofzenix.com/"]
    src = np.array(original.convert("L")) < 128  # dark module pixels
    new = np.array(gold.convert("RGB"))
    assert np.array_equal(src, new.mean(axis=-1) > 100)  # gold exactly where the original is dark
    assert tuple(new[0, 0]) == BLACK and tuple(new[165, 40]) in (GOLD, BLACK)  # black quiet zone
    assert contrast(GOLD, BLACK) >= 7


def test_company_logo_is_the_original_shape_in_gold():
    original = np.array(Image.open(SRC / "sofzenix-logo.webp.png").convert("RGBA"))
    gold = Image.open(OUT / "sofzenix-logo-gold.png")
    assert gold.format == "PNG" and gold.mode == "RGBA" and gold.size == (1326, 818)
    g = np.array(gold)
    assert np.array_equal(g[..., 3], original[..., 3])  # identical shapes, lettering, edges and transparency
    visible = g[..., 3] > 0
    assert (g[visible][:, :3] == GOLD).all()  # only the colour changed
