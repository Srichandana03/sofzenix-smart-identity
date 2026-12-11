"""Sample client visiting cards (PNG) for testing the upload + OCR workflow.

The people, companies and contact details are FICTIONAL (reserved *.example domains, 98xxx demo numbers). The cards
are plain text designs in different styles (gold on black, white on navy, dark on white, transparent PNG). Card 4's
back carries a QR code to an outside address, as some real cards do. Card 5 ("photo") imitates a phone photograph of
a gold-on-black PVC card held in a hand (rotated, blurred, textured background): a synthetic stand-in for a real
client's photographed card, so no real person's card is needed in the repository.

Usage (from backend/): python -m scripts.sample_cards [output_dir]   (default: ../references/sample-cards)
"""
import io
import sys
from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parents[1] / "app" / "assets" / "fonts"
W, H = 1050, 600  # CR80 at ~310 DPI

CARDS = [
    {"slug": "lotus-interiors", "bg": (11, 11, 12, 255), "fg": (201, 169, 97, 255),
     "front": [("Meera Krishnan", "FjallaOne-Regular", 64), ("Managing Director", "Poppins-SemiBold", 30),
               ("Lotus Interiors Pvt Ltd", "Poppins-Bold", 36)],
     "back": [("+91 98490 11223", "Inter-Regular", 30), ("meera@lotus-interiors.example", "Inter-Regular", 30),
              ("www.lotus-interiors.example", "Inter-Regular", 30),
              ("Plot 42, Road No. 36, Jubilee Hills", "Inter-Regular", 28), ("Hyderabad 500033", "Inter-Regular", 28)],
     "expect": {"full_name": "Meera Krishnan", "designation": "Managing Director", "company_name": "Lotus Interiors Pvt Ltd",
                "mobile": "+91 98490 11223", "email": "meera@lotus-interiors.example",
                "website": "www.lotus-interiors.example"}},
    {"slug": "nimbus-cloud", "bg": (16, 24, 48, 255), "fg": (240, 240, 240, 255),
     "front": [("Arjun Mehta", "Poppins-Bold", 58), ("Senior Software Engineer", "Poppins-Regular", 30),
               ("Nimbus Cloud Technologies", "Poppins-SemiBold", 34), ("M: +91 98765 40321", "Inter-Regular", 28),
               ("arjun.mehta@nimbuscloud.example", "Inter-Regular", 28), ("www.nimbuscloud.example", "Inter-Regular", 28)],
     "back": [],
     "expect": {"full_name": "Arjun Mehta", "designation": "Senior Software Engineer",
                "company_name": "Nimbus Cloud Technologies", "mobile": "+91 98765 40321",
                "email": "arjun.mehta@nimbuscloud.example", "website": "www.nimbuscloud.example"}},
    {"slug": "sunrise-clinic", "bg": (255, 255, 255, 255), "fg": (20, 20, 20, 255),
     "front": [("Sunrise Skin Clinic", "CrimsonText-Bold", 46), ("Dr. Kavya Rao", "Poppins-Bold", 52),
               ("Consultant Dermatologist", "Poppins-Regular", 30), ("Ph: +91 98480 55660", "Inter-Regular", 28),
               ("care@sunriseclinic.example", "Inter-Regular", 28),
               ("12, MG Road, Near City Bus Stand, Vijayawada 520010", "Inter-Regular", 24)],
     "back": [],
     "expect": {"full_name": "Dr. Kavya Rao", "designation": "Consultant Dermatologist",
                "company_name": "Sunrise Skin Clinic", "mobile": "+91 98480 55660",
                "email": "care@sunriseclinic.example"}},
    {"slug": "orbit-logistics", "bg": (0, 0, 0, 0), "fg": (214, 180, 110, 255),
     "front": [("Rahul Varma", "Poppins-Bold", 56), ("Operations Manager", "Poppins-Regular", 30),
               ("Orbit Logistics LLP", "Poppins-SemiBold", 36), ("+91 98111 22334", "Inter-Regular", 28),
               ("rahul@orbitlogistics.example", "Inter-Regular", 28)],
     "back": [("Scan for our brochure", "Poppins-Regular", 28)], "qr": "https://brochure.example.org/orbit",
     "expect": {"full_name": "Rahul Varma", "designation": "Operations Manager", "company_name": "Orbit Logistics LLP",
                "mobile": "+91 98111 22334", "email": "rahul@orbitlogistics.example"}},
    {"slug": "kiran-desai-photo", "bg": (12, 12, 11, 255), "fg": (214, 178, 96, 255), "photo": True,
     "front": [("Kiran Desai", "FjallaOne-Regular", 66), ("Founder & CEO", "Poppins-SemiBold", 30),
               ("Example Studio LLP", "Poppins-SemiBold", 36)],
     "back": [], "qr": "https://cards.example.org/k7Qx",
     "expect": {"full_name": "Kiran Desai", "designation": "Founder & CEO", "company_name": "Example Studio LLP",
                "mobile": None, "email": None, "website": None}},
]


def _render(lines, bg, fg, qr_url=None) -> bytes:
    im = Image.new("RGBA", (W, H), bg)
    d = ImageDraw.Draw(im)
    fonts = [ImageFont.truetype(str(FONTS / f"{name}.ttf"), size) for _, name, size in lines]
    gap = 22
    heights = [d.textbbox((0, 0), t, font=f)[3] for (t, _, _), f in zip(lines, fonts, strict=True)]
    total = sum(heights) + gap * (len(lines) - 1) + (300 if qr_url else 0)
    y = (H - total) / 2
    if qr_url:
        q = segno.make(qr_url, error="m")
        buf = io.BytesIO()
        q.save(buf, kind="png", scale=8, border=4, dark=fg[:3], light=(11, 11, 12))
        qi = Image.open(buf).convert("RGBA").resize((280, 280), Image.NEAREST)
        im.paste(qi, ((W - 280) // 2, int(y)))
        y += 300
    for (t, _, _), f, h in zip(lines, fonts, heights, strict=True):
        w = d.textlength(t, font=f)
        d.text(((W - w) / 2, y), t, font=f, fill=fg)
        y += h + gap
    out = io.BytesIO()
    if bg[3] == 255:
        im = im.convert("RGB")
    im.save(out, "PNG")
    return out.getvalue()


def _photograph(png: bytes, seed: int) -> bytes:
    """Make a flat card look like a phone photo: rounded corners, a hand-coloured shape and a patterned green cloth
    behind it, a slight rotation, mild blur and JPEG-like softness. Deterministic (fixed seed)."""
    import random

    from PIL import ImageFilter
    rnd = random.Random(seed)
    card = Image.open(io.BytesIO(png)).convert("RGBA")
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=36, fill=255)
    card.putalpha(mask)
    bg = Image.new("RGB", (1300, 820), (64, 150, 70))
    d = ImageDraw.Draw(bg)
    for _ in range(160):  # leafy cloth pattern
        x, y, r = rnd.randrange(1300), rnd.randrange(820), rnd.randrange(12, 60)
        d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice([(170, 220, 160), (40, 120, 55), (120, 190, 110)]))
    d.rounded_rectangle((0, 300, 420, 820), radius=120, fill=(150, 104, 80))  # a hand holding the card
    rotated = card.rotate(-2.2, resample=Image.BICUBIC, expand=True)
    bg.paste(rotated, ((1300 - rotated.width) // 2, (820 - rotated.height) // 2), rotated)
    bg = bg.filter(ImageFilter.GaussianBlur(1.1))
    jpeg = io.BytesIO()
    bg.save(jpeg, "JPEG", quality=72)
    out = io.BytesIO()
    Image.open(jpeg).save(out, "PNG")
    return out.getvalue()


def card_pngs(card: dict) -> tuple[bytes, bytes | None]:
    front = _render(card["front"], card["bg"], card["fg"])
    back = _render(card["back"], card["bg"], card["fg"], card.get("qr")) if card["back"] or card.get("qr") else None
    if card.get("photo"):
        front, back = _photograph(front, 1), back and _photograph(back, 2)
    return front, back


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for c in CARDS:
        front, back = card_pngs(c)
        (out / f"{c['slug']}-front.png").write_bytes(front)
        if back:
            (out / f"{c['slug']}-back.png").write_bytes(back)
    print(f"Wrote {len(CARDS)} sample cards to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "references" / "sample-cards")
