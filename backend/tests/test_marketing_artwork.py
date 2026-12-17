"""Website card pictures carry only Sofzenix branding (client request 2026-12-17).

Every marketing picture (flat faces in frontend/public/cards and the studio renders) must show "Powered by" with the
official logo on the front and the OFFICIAL company QR code on the back: the address, error-correction level and
symbol details must equal those of references/company-branding/sofzenix-company-qr.webp.png (an earlier sample code
that also opened www.sofzenix.com had a different level). No fictional person or company may remain. Client cards are
not affected: they are built from the client's published details with the client's own code (test_physical_cards)."""
import io
import re
from pathlib import Path

import pytest
import zxingcpp
from PIL import Image

from app.services import ocr
from app.services.client_designs import DESIGN_CODES
from scripts import card_artwork

ROOT = Path(__file__).resolve().parents[2]
CARDS = ROOT / "frontend" / "public" / "cards"
OLD_SAMPLES = ["Aarav", "Mehta", "Isha", "Kapoor", "Rohan", "Iyer", "Meera", "Nair", "Kabir", "Anand", "Tara", "Sen ",
               "Vikram", "Ananya", "Neel", "Shah", "Northline", "Atelier", "Gridform", "Lumen", "Heritage",
               "Third Street", "Rao Advisory", "Fern", "Copper Table", "Director", "Architect", "Executive"]


def official():
    r = zxingcpp.read_barcodes(Image.open(card_artwork.BRANDING / "sofzenix-company-qr.webp.png").convert("L"))
    assert len(r) == 1
    return r[0]


def codes(path: Path):
    return zxingcpp.read_barcodes(Image.open(path).convert("L"))


def test_official_pattern_is_read_from_the_supplied_image_and_used_unchanged():
    rows = card_artwork.official_qr_rows()  # raises if the pattern does not reproduce every pixel of the image
    assert len(rows) == 25 and all(len(r) == 25 for r in rows)
    for code in DESIGN_CODES:
        layout, _logo = card_artwork.marketing_layout(code, rows)
        qr = next(e for e in layout["back"]["elements"] if e["type"] == "qr")
        assert qr["rows"] == rows and qr["quiet"] == 4
        assert card_artwork.contrast(qr["dark"], qr["light"]) >= 7
        assert not [e for e in layout["front"]["elements"] if e["type"] == "text" and e["text"] != "Powered by"]
        assert not [e for e in layout["back"]["elements"] if e["type"] == "text"]


@pytest.mark.parametrize("name", [f"{c}-back.webp" for c in DESIGN_CODES] + [f"{c}.webp" for c in DESIGN_CODES]
                         + ["hero-wide.webp", "hero-tall.webp"])
def test_every_picture_carries_the_official_company_qr(name):
    o = official()
    found = codes(CARDS / name)
    assert [r.text for r in found] == [card_artwork.COMPANY_URL], name
    assert (found[0].ec_level, found[0].extra) == (o.ec_level, o.extra), f"{name}: not the official code"


def test_fronts_say_powered_by_sofzenix_and_name_nobody():
    if not ocr.available():
        pytest.skip("OCR engine not installed")
    for name in [f"{c}-front.webp" for c in DESIGN_CODES] + [f"{c}.webp" for c in DESIGN_CODES] + ["custom.webp",
                                                                                                    "hero-wide.webp"]:
        buf = io.BytesIO()
        Image.open(CARDS / name).convert("RGB").save(buf, "PNG")
        text = " ".join(line.text for line in ocr.read_side(buf.getvalue(), "front").lines)
        assert not [w for w in OLD_SAMPLES if w.lower() in text.lower()], (name, text)
        if name.endswith("-front.webp"):
            assert re.search(r"powered\s*by", text, re.I) and "SOFZENIX" in text.upper(), (name, text)


def test_website_lists_no_sample_people():
    src = (ROOT / "frontend" / "src" / "lib" / "card-designs.ts").read_text(encoding="utf-8")
    site = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "frontend" / "src" / "components" / "site").glob("*.tsx")
                   if p.name != "phone-demo.tsx")  # the phone demo shows a labelled fictional profile, not a card
    for word in ("Aarav", "Isha Kapoor", "Rohan Iyer", "Meera Nair", "Kabir Anand", "Tara Sen", "Vikram Rao",
                 "Ananya Das", "Neel Shah", "sample:"):
        assert word not in src and word not in site, word
